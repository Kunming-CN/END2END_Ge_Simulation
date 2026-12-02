"""Small predeclared off-grid validation after freezing GeGI ADC position fitting.

No training nodes, algorithm settings, noise levels or gates are changed here.
Native controls and ADC observations remain distinct from their score-only truth.
"""
from __future__ import annotations
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import time

import numpy as np

import gegi_blind_native as native
import scenario_workflow as W

POINTS=((.11,-.31,-1.7),(-.19,.29,3.2))
PHASES_NS=(3.7,11.9)
ONSET_NS=173.7
NOISE_SEED_BASE=2026120200


def recipe():
    return [{'role':'holdout','cell':list(cell),'coordinates':list(xyz)}
            for cell in native.CONTROL_CELLS for xyz in POINTS]


def cases():
    result=[{'case_class':'single','sites':[{'point_index':i,'energy_keV':280.+25*i}]} for i in range(8)]
    for j in range(2):
        for label,indices,energies in (('ordinary_two_site',(j,4+j),(170.,430.)),
                                      ('shared_y',(j,2+j),(190.,370.)),
                                      ('shared_x',(4+j,6+j),(160.,440.))):
            result.append({'case_class':label,'sites':[{'point_index':index,'energy_keV':energy} for index,energy in zip(indices,energies,strict=True)]})
    return result


def checked_positions(value):
    points=value['points'];expected=[cell for cell in native.CONTROL_CELLS for _ in range(2)]
    W.require(len(points)==8 and [tuple(p['cell']) for p in points]==expected,
              'Declare two ordered independent positions in each of the four supported control cells.')
    seen=set();old=(*native.CONTROL_POINTS,*POINTS)
    for point in points:
        xyz=point['coordinates'];key=(tuple(point['cell']),tuple(xyz))
        W.require(point['role']=='holdout' and len(xyz)==3 and all(type(v) in (int,float) and np.isfinite(v) for v in xyz) and
            -.4<xyz[0]<.4 and -.4<xyz[1]<.4 and -5.<xyz[2]<5. and key not in seen,
            'Use distinct finite off-grid positions inside the frozen supported domain.')
        W.require(not any(all(abs(a-b)<=1e-12 for a,b in zip(xyz,prior,strict=True)) for prior in old) and
            not (all(any(abs(v-node)<=1e-12 for node in (-.4,-.2,0.,.2,.4)) for v in xyz[:2]) and
                 any(abs(xyz[2]-node)<=1e-12 for node in range(-5,6))),
            'Fresh positions must differ from every old control and training lattice node.')
        seen.add(key)
    return points


def prepare(output, parent, *, positions_json=None, noise_seed_base=NOISE_SEED_BASE):
    output=Path(output).resolve();parent=Path(parent).resolve();parent,base,_=native.checked_plan(parent)
    spec=Path(positions_json).resolve() if positions_json is not None else None
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
              (not output.exists() or all(p.resolve()==spec for p in output.iterdir())),
              'Use an empty project-local independent-validation directory; reference existing calibration read-only.')
    W.require(type(noise_seed_base) is int and 0<=noise_seed_base and noise_seed_base+28<2**64,'Use a valid predeclared ADC noise-seed range.')
    grid=parent/'lateral-refinement/gegi-direct-lattice.npz'
    W.require(grid.is_file() and (parent/'blind-fits-cubic.json.gz').is_file(),'Freeze the completed direct bank and cubic fit before independent controls.')
    with gzip.open(parent/'blind-fits-cubic.json.gz','rt',encoding='utf-8') as stream:frozen=json.load(stream)
    W.require(frozen['source_sha256']==W.sha(Path(__file__).with_name('gegi_blind_position.py')) and frozen['interpolation']=='cubic_tensor' and
              frozen['direct_grid']['sha256']==W.sha(grid),'The final development algorithm or direct bank changed before validation.')
    points=checked_positions(W.read(spec)) if spec is not None else recipe();output.mkdir(parents=True,exist_ok=True)
    request=native.mixed.native_request(output,len(points),response_mode='native_signals_only_v1',drift_cap_ns=1000.,corrected_native=True)
    refs=('gegi_blind_native.py','gegi_blind_validation.py','gegi_blind_position.py','gegi_joint_two_site.py',
          'gegi_joint_calibration.py','gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py')
    plan={'kind':native.KIND,'points':points,'injection_energy_keV':native.ENERGY_KEV,
        'center_calibration':base['center_calibration'],'native_request_sha256':W.sha(request),
        'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},
        'frozen_algorithm_sha256':frozen['source_sha256'],'calibration_root':parent.relative_to(W.ROOT).as_posix(),
        'direct_grid':{'ref':grid.relative_to(W.ROOT).as_posix(),'sha256':W.sha(grid)},
        'development_fit_sha256':W.sha(parent/'blind-fits-cubic.json.gz'),
        'position_spec_binding':None if spec is None else {'ref':spec.relative_to(W.ROOT).as_posix(),'sha256':W.sha(spec)},
        'internal_estimator_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in ('gegi_blind_position.py','gegi_native_forward_refinement.py','gegi_native_local_fit.py')},
        'phases_ns':list(PHASES_NS),'onset_ns':ONSET_NS,'noise_seed_base':noise_seed_base,'cases':cases(),
        'scope':'Predeclared eight new off-grid native positions after freezing training, cubic interpolation, fit model, noise and gates. Fourteen physical cases have two conditional noise/ADC phase realizations; no experimental validation.'}
    native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'independent_positions':len(points),'physical_cases':len(plan['cases']),'ADC_observations':len(plan['cases'])*len(PHASES_NS),
            'frozen_algorithm_sha256':plan['frozen_algorithm_sha256'],'points':points}


def checked(output):
    output,plan,request=native.checked_plan(output)
    W.require(plan['frozen_algorithm_sha256']==W.sha(Path(__file__).with_name('gegi_blind_position.py')) and
              W.sha(W.ROOT/plan['direct_grid']['ref'])==plan['direct_grid']['sha256'], 'Frozen validation algorithm or calibration changed.')
    W.require(all(W.sha(Path(__file__).with_name(ref))==h for ref,h in plan.get('internal_estimator_sha256',{}).items()),'Frozen internal estimator changed.')
    binding=plan.get('position_spec_binding')
    W.require(binding is None or W.sha(W.ROOT/binding['ref'])==binding['sha256'],'Predeclared position specification changed.')
    return output,plan,request


def acquire(output):
    import gegi_blind_position as B
    output,plan,_=checked(output);parent=W.ROOT/plan['calibration_root']
    if (output/'adc-complete.json').exists():
        receipt=W.read(output/'adc-complete.json')
        W.require(all(W.sha(output/ref)==h for ref,h in receipt['artifacts'].items()),'Independent ADC controls changed.')
        return receipt
    manifest,_=B.load_bank(parent);native_complete=W.read(output/'native-complete.json')
    W.require(native_complete['plan_sha256']==W.sha(output/'plan.json') and
              all(W.sha(output/ref)==h for ref,h in native_complete['artifacts'].items()) and
              native_complete['native_response_identity']==manifest['native_response_identity'],'Independent native controls changed.')
    store=native.open_store(output);prepared={};records={r['event_id']:r for r in native_complete['records']}
    try:
        for ordinal,point in enumerate(plan['points']):
            saved,signals=store.read(ordinal,0,with_signals=True)
            if native.center.qualify_cell(saved,signals,tuple(point['cell'])):
                prepared[ordinal]=B.pulse.prepare_native(signals,manifest['channels'],terminal_complete=True)
    finally:store.close()
    truth=[];observations=[];windows={};readout=[]
    for case_id,case in enumerate(plan['cases']):
        for realization,phase in enumerate(plan['phases_ns']):
            oid=len(truth);sites=case['sites'];seed=plan['noise_seed_base']+oid
            truth.append({'observation_id':oid,'case_id':case_id,'realization':realization,'case_class':case['case_class'],
                'onset_ns':plan['onset_ns'],'phase_ns':phase,'noise_seed':seed,
                'sites':[{'native_event_id':s['point_index'],'cell':records[s['point_index']]['cell'],
                          'position_mm':records[s['point_index']]['position_mm'],'energy_keV':s['energy_keV']} for s in sites]})
            if any(s['point_index'] not in prepared for s in sites):
                observations.append({'observation_id':oid,'status':'unknown_native_response'});continue
            times,codes=B.pulse.acquire([(prepared[s['point_index']],plan['onset_ns'],s['energy_keV']/native.ENERGY_KEV) for s in sites],
                                       phase_ns=phase,noise_seed=seed,window_end_ns=6000.)
            found=B.pulse.reconstruct(times,codes,channels=manifest['channels'])
            readout.append({'observation_id':oid,'events':found,'adc_codes_sha256':native.storage.sha(np.asarray(codes,dtype='<i4'))})
            if len(found['events'])!=1 or found['saturated_contact_ids']:
                observations.append({'observation_id':oid,'status':'unknown_trigger_multiplicity_or_saturation','trigger_count':len(found['events'])});continue
            event=found['events'][0];trigger=int(np.argmin(abs(times-event['trigger_time_ns'])))
            indices=trigger+np.arange(-B.joint.TRIGGER_INDEX,len(B.joint.SAMPLE_NS)-B.joint.TRIGGER_INDEX)
            if indices[0]<0 or indices[-1]>=codes.shape[1]:
                observations.append({'observation_id':oid,'status':'unknown_adc_window'});continue
            windows[str(oid)]=np.asarray(codes[:,indices],dtype='<i4')
            collectors=[{'contact_id':r['contact_id'],'slow_energy_keV':r['slow_energy_keV'],'flags':r['flags']}
                        for r in event['channels'] if r['slow_energy_keV'] is not None and r['slow_energy_keV']>=5. and r['contact_id'] not in (17,34)]
            observations.append({'observation_id':oid,'status':'measured','trigger_time_ns':event['trigger_time_ns'],
                                 'measured_collectors':collectors,'readout_flags':event['flags']})
    B.write_gzip(output/'observations.json.gz',{'kind':'gegi_blind_position_observations_v1','observations':observations,
        'native_response_identity':native_complete['native_response_identity'],'frozen_algorithm_sha256':plan['frozen_algorithm_sha256'],
        'direct_grid':plan['direct_grid'],'calibration_root':plan['calibration_root'],'generation_plan_sha256':W.sha(output/'plan.json')})
    with (output/'adc-windows.npz').open('xb') as stream:np.savez_compressed(stream,**windows)
    W.write(output/'truth-score-only.json',truth);B.write_gzip(output/'readout-receipts.json.gz',readout)
    result={'requested':len(truth),'measured':len(windows),'independent_positions':len(plan['points']),
        'physical_cases':len(plan['cases']),'conditional_realizations_per_case':len(plan['phases_ns']),
        'observation_status':dict(Counter(r['status'] for r in observations)),
        'generation_plan_sha256':W.sha(output/'plan.json'),
        'artifacts':{ref:W.sha(output/ref) for ref in ('observations.json.gz','adc-windows.npz','truth-score-only.json','readout-receipts.json.gz')}}
    W.write(output/'adc-complete.json',result);return result


def fit(output, calibration_root=None):
    import gegi_blind_position as B
    output=Path(output).resolve();receipt=W.read(output/'adc-complete.json')
    W.require(all(W.sha(output/ref)==receipt['artifacts'][ref] for ref in ('observations.json.gz','adc-windows.npz')),'Retained independent ADCs changed.')
    observed=B.read_gzip(output/'observations.json.gz')
    if calibration_root is None:
        output,plan,_=checked(output);parent=W.ROOT/plan['calibration_root'];plan_sha=W.sha(output/'plan.json')
    else:
        # This branch deliberately never opens the injection plan or its coordinates.
        parent=Path(calibration_root).resolve();plan=observed;plan_sha=observed['generation_plan_sha256']
        W.require(parent==W.ROOT/observed['calibration_root'] and plan_sha==receipt['generation_plan_sha256'] and
            observed['frozen_algorithm_sha256']==W.sha(Path(__file__).with_name('gegi_blind_position.py')) and
            W.sha(W.ROOT/observed['direct_grid']['ref'])==observed['direct_grid']['sha256'],
            'Blinded ADC metadata or frozen calibration binding changed.')
    manifest,templates=B.load_bank(parent,W.ROOT/plan['direct_grid']['ref'],'cubic_tensor')
    W.require(observed['native_response_identity']==manifest['native_response_identity'],'Independent ADC and bank native identities differ.')
    begun=time.perf_counter();rows=[]
    with np.load(output/'adc-windows.npz',allow_pickle=False) as windows,B.Monitor(output) as monitor:
        for row in observed['observations']:
            fitted=({'status':row['status'],'alternatives':[]} if row['status']!='measured' else
                B.fit_observation(windows[str(row['observation_id'])]*B.digital._LSB_V,row['measured_collectors'],templates))
            rows.append({'observation_id':row['observation_id'],**fitted})
            W.write(output/'fit-progress.json',{'completed':len(rows),'requested':len(observed['observations']),'status_counts':dict(Counter(r['status'] for r in rows))})
    result={'kind':B.KIND,'fits':rows,'source_sha256':plan['frozen_algorithm_sha256'],'validation_plan_sha256':plan_sha,
            'direct_grid':plan['direct_grid'],'interpolation':'cubic_tensor','elapsed_seconds':time.perf_counter()-begun,
            'input_sha256':{ref:W.sha(output/ref) for ref in ('observations.json.gz','adc-windows.npz')},
            'status_counts':dict(Counter(r['status'] for r in rows))}
    B.write_gzip(output/'frozen-blind-fits.json.gz',result);W.write(output/'fit-resources.json',monitor.data)
    return {k:v for k,v in result.items() if k!='fits'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','collect','acquire','fit','score'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--parent',type=Path)
    parser.add_argument('--positions-json',type=Path);parser.add_argument('--noise-seed-base',type=int,default=NOISE_SEED_BASE)
    parser.add_argument('--calibration-root',type=Path);args=parser.parse_args()
    if args.stage=='prepare':result=prepare(args.output,args.parent,positions_json=args.positions_json,noise_seed_base=args.noise_seed_base)
    elif args.stage=='collect':checked(args.output);result=native.collect(args.output)
    elif args.stage=='acquire':result=acquire(args.output)
    elif args.stage=='fit':result=fit(args.output,args.calibration_root)
    else:
        import gegi_blind_position as B
        checked(args.output);result=B.score_controls(args.output,'frozen-blind-fits')
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','artifacts','native_response_identity','by_independent_position')},allow_nan=False))


if __name__=='__main__':main()
