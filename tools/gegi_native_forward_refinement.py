"""One measured direct-native local refinement prefix from a sealed blind fit.

Preparation and numerical tests never launch Julia. ``run-prefix`` uses the
existing Windows NumPy/native worker and must be scheduled by the root owner.
The fit path reads measured ADCs and blind parameters only; it never reads truth.
"""
from __future__ import annotations
import argparse
import gzip
import json
import math
from pathlib import Path
import time

import numpy as np

import gegi_blind_native as native
import gegi_calibration_admission as admission
import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_pulse_stream as pulse
from gegi_resource_monitor import Monitor,available_memory
import scenario_workflow as W

KIND='gegi_native_local_forward_prefix_v1'
SAMPLE_NS=np.arange(-4,digital._TIMING['gate_ns'][1]//digital._DT+1)*digital._DT
SIGMA_V=math.sqrt(digital._PROFILE['optional_noise_rms_V']**2+digital._LSB_V**2/12)
POSITION_STEP_MM=.02
ONSET_STEP_NS=.1


def read_gzip(path):
    with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)


def project_tail(voltage):
    decay=np.exp(-SAMPLE_NS/digital._TAU)
    return voltage-(voltage@decay/(decay@decay))[:,None]*decay


def predict(parameters,cells,site_response):
    point=np.asarray(parameters,dtype=float);n=len(cells)
    return sum(energy*site_response(xyz,cell,float(point[-1]))
               for (*xyz,energy),cell in zip(point[:-1].reshape(n,4),cells,strict=True))


def linearize(parameters,cells,observed,site_response,*,position_step_mm=POSITION_STEP_MM,onset_step_ns=ONSET_STEP_NS):
    """Direct xyz differences; exact linear energy and same-pulse onset differences."""
    point=np.asarray(parameters,dtype=float);n=len(cells);model=predict(point,cells,site_response)
    residual=(project_tail(model-observed)/SIGMA_V).ravel();columns=[]
    for (*xyz,energy),cell in zip(point[:-1].reshape(n,4),cells,strict=True):
        xyz=np.asarray(xyz)
        for axis in range(3):
            plus=xyz.copy();minus=xyz.copy();plus[axis]+=position_step_mm;minus[axis]-=position_step_mm
            derivative=energy*(site_response(plus,cell,point[-1])-site_response(minus,cell,point[-1]))/(2*position_step_mm)
            columns.append((project_tail(derivative)/SIGMA_V).ravel())
        columns.append((project_tail(site_response(xyz,cell,point[-1]))/SIGMA_V).ravel())
    plus=point.copy();minus=point.copy();plus[-1]+=onset_step_ns;minus[-1]-=onset_step_ns
    derivative=(predict(plus,cells,site_response)-predict(minus,cells,site_response))/(2*onset_step_ns)
    columns.append((project_tail(derivative)/SIGMA_V).ravel())
    return residual,np.column_stack(columns)


def local_prefix(parameters,cells,observed,site_response,bounds,*,step_solver='unconstrained'):
    """One scaled Gauss--Newton step with measured backtracking, not convergence."""
    point=np.asarray(parameters,dtype=float);lo,hi=map(np.asarray,bounds)
    if step_solver not in ('unconstrained','bounded_active_set'):
        raise ValueError('Select the declared unconstrained or bounded-active-set native step.')
    if (observed.shape!=(34,len(SAMPLE_NS)) or not np.isfinite(observed).all() or
            point.shape!=(4*len(cells)+1,) or not np.isfinite(point).all() or
            np.any(point<=lo) or np.any(point>=hi)):
        raise ValueError('Use a finite supported interior blind start and all34 measured ADC voltages.')
    residual,jacobian=linearize(point,cells,observed,site_response)
    scales=np.asarray([v for _ in cells for v in (.25,.25,.25,10.)]+[2.])
    scaled=jacobian*scales;singular=np.linalg.svd(scaled,compute_uv=False)
    if step_solver=='unconstrained':
        step,_,rank,_=np.linalg.lstsq(scaled,-residual,rcond=None)
    else:
        rank=int(np.linalg.matrix_rank(scaled))
    initial_cost=float(residual@residual);initial_rms=float(np.sqrt(np.mean(residual**2)))
    result={'status':'unknown_native_local_rank' if rank<len(point) else 'no_native_decrease',
        'initial_parameters':point.tolist(),'parameters':point.tolist(),'initial_native_objective_chi2':initial_cost,
        'initial_native_weighted_residual_rms':initial_rms,'native_weighted_residual_rms':initial_rms,
        'initial_native_scaled_jacobian_singular_values':singular.tolist(),'local_rank':int(rank),
        'position_difference_step_mm':POSITION_STEP_MM,'onset_difference_step_ns':ONSET_STEP_NS,'trials':[],
        'scope':'One direct-forward linearization and residual-checked step. No convergence or calibrated covariance claim.'}
    if rank<len(point):return result
    if step_solver=='bounded_active_set':
        import gegi_bounded_gauss_newton as bounded
        linear=bounded.bounded_step(jacobian,residual,point,lo,hi,scales)
        result.update(step_solver=step_solver,bounded_linear_step=linear)
        if linear['status']!='bounded_linear_kkt_satisfied':
            result['status']='unknown_bounded_linear_subproblem';return result
        step=np.asarray(linear['step']);inside_lo,inside_hi=bounded.interior_bounds(lo,hi)
    else:
        step=step/max(1.,float(np.linalg.norm(step)))*scales
    for fraction in (1.,.5,.25,.125):
        trial=point+fraction*step
        if step_solver=='bounded_active_set':
            # The endpoints and segment are already feasible. Only contain
            # final floating-point interpolation at the strict open endpoints.
            trial=np.minimum(inside_hi,np.maximum(inside_lo,trial))
        if np.any(trial<=lo) or np.any(trial>=hi):
            result['trials'].append({'fraction':fraction,'status':'outside_declared_support'});continue
        try:
            remainder=(project_tail(predict(trial,cells,site_response)-observed)/SIGMA_V).ravel()
        except NativePointUnavailable as error:
            error.prefix_context={**result,'failed_trial_fraction':fraction,'failed_trial_parameters':trial.tolist()}
            raise
        cost=float(remainder@remainder)
        result['trials'].append({'fraction':fraction,'status':'evaluated','native_objective_chi2':cost,
                                 'native_weighted_residual_rms':float(np.sqrt(np.mean(remainder**2)))})
        if cost<initial_cost:
            result.update(status='native_step_decreased',parameters=trial.tolist(),native_objective_chi2=cost,
                          native_weighted_residual_rms=float(np.sqrt(np.mean(remainder**2))))
            break
    return result


def prepare(output,source,*,observation_id=16,fit_name='blind-fits-cubic'):
    output=Path(output).resolve();source=Path(source).resolve()
    W.require(output.is_relative_to(source) and output!=source and (not output.exists() or not any(output.iterdir())),
              'Use a new local prefix directory below the retained ADC source.')
    observed=read_gzip(source/'observations.json.gz');fits=read_gzip(source/(fit_name+'.json.gz'))
    W.require(fits['source_sha256']==W.sha(Path(__file__).with_name('gegi_blind_position.py')),
              'The initial blind-fit algorithm changed.')
    observation=next(row for row in observed['observations'] if row['observation_id']==observation_id)
    fitted=next(row for row in fits['fits'] if row['observation_id']==observation_id)
    W.require(observation['status']=='measured' and fitted['status']=='fitted' and len(fitted['alternatives'])==1 and
              len(fitted['alternatives'][0]['cells'])==2,'Choose the predeclared compatible single-mode two-site observation.')
    for ref in ('observations.json.gz','adc-windows.npz'):
        W.require(fits['input_sha256'][ref]==W.sha(source/ref),'Initial fit and retained ADC inputs differ.')
    initial=fitted['alternatives'][0];cells=initial['cells'];ready=W.read(source/'native-ready.json')
    geometry={row['id']:row for row in ready['channels']};pitch=geometry[2]['strip_center_mm']-geometry[1]['strip_center_mm']
    parameters=[v for xyz,energy in zip(initial['positions_mm'],initial['energies_keV'],strict=True) for v in (*xyz,energy)]
    parameters.append(initial['onset_relative_to_trigger_ns'])
    lower=[];upper=[]
    for cell in cells:
        x,y=(geometry[cid]['strip_center_mm'] for cid in cell)
        lower.extend((x-.4*pitch,y-.4*pitch,-5.,.01));upper.extend((x+.4*pitch,y+.4*pitch,5.,3*sum(initial['energies_keV'])))
    lower.append(-40.);upper.append(20.)
    output.mkdir(parents=True,exist_ok=True)
    request=native.mixed.native_request(output,1,response_mode='native_signals_only_v1',
        event_id_policy=native.mixed.STREAMING_EVENT_ID_POLICY,drift_cap_ns=1000.,corrected_native=True)
    refs=('gegi_native_forward_refinement.py','gegi_blind_native.py','gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py')
    plan={'kind':KIND,'observation_id':observation_id,'cells':cells,'parameters':parameters,'bounds':[lower,upper],
        'parameter_order':[f'{axis}{i+1}_{unit}' for i in range(len(cells))
                           for axis,unit in (('x','mm'),('y','mm'),('z','mm'),('energy','keV'))]+['onset_ns'],
        'initial_blind_algorithm_sha256':fits['source_sha256'],'native_injection_energy_keV':native.ENERGY_KEV,
        'sample_time_from_trigger_ns':SAMPLE_NS.tolist(),'native_response_identity':observed['native_response_identity'],
        'initial_interpolated_weighted_residual_rms':initial['weighted_residual_rms'],
        'input_binding':{ref:{'ref':(source/ref).relative_to(W.ROOT).as_posix(),'sha256':W.sha(source/ref)}
                         for ref in ('observations.json.gz','adc-windows.npz',fit_name+'.json.gz')},
        'native_request_sha256':W.sha(request),'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},
        'position_difference_step_mm':POSITION_STEP_MM,'onset_difference_step_ns':ONSET_STEP_NS,
        'energy_linearity_assumption':'The matching native request has diffusion and self-repulsion disabled; fixed 500keV native responses scale linearly before shared preamplifier sampling.',
        'scope':f'Predeclared observation{observation_id}; all34 ADC, blind positions/energy/onset only. One native-forward prefix; no truth, new transport, field solve, training lattice or noise/gate changes.'}
    native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'observation_id':observation_id,'cells':cells,'initial_parameters':parameters,
            'position_native_evaluations_for_linearization':14,'extra_native_evaluations_per_trial':2,
            'native_started':False,'plan_sha256':W.sha(output/'plan.json')}


def checked(output):
    output=Path(output).resolve();plan=W.read(output/'plan.json');request=W.read(output/'native-request.json')
    W.require(plan['kind']==KIND and W.sha(output/'native-request.json')==plan['native_request_sha256'] and
        all(W.sha(Path(__file__).with_name(ref))==h for ref,h in plan['source_sha256'].items()) and
        all(W.sha(W.ROOT/b['ref'])==b['sha256'] for b in plan['input_binding'].values()),'Forward-prefix inputs or implementation changed.')
    return output,plan,request


class NativePointUnavailable(W.ControlError):
    """A retained known native domain/collection failure for one queried point."""
    def __init__(self,record):
        super().__init__('Direct native response unavailable; original input/failure is retained.')
        self.record=record


class NativeResponse:
    def __init__(self,worker,store,channels,output,monitor):
        self.worker=worker;self.store=store;self.channels=channels;self.output=output;self.monitor=monitor
        self.cache={};self.records=[];self.new_groups=0;self.unavailable={}

    def __call__(self,position,cell,onset):
        xyz=tuple(float(v) for v in position);key=(tuple(cell),xyz)
        if key in self.unavailable:raise NativePointUnavailable(self.unavailable[key])
        if key not in self.cache:
            ordinal=len(self.records);group={'event_id':ordinal,'group_id':0,'primary_time_ns':0.,'group_origin_time_ns':0.,
                'horizon_ns':100000.,'refinement_role':'blind_forward_response',
                'steps':[{'raw_row_index':0,'position_mm':list(xyz),'time_ns':0.,'energy_keV':native.ENERGY_KEV}]}
            digest=storage.sha(storage.encoded(group));cached=self.store.has(ordinal,0,digest);begun=time.perf_counter()
            saved=self.worker.process_group(group,self.store);_,signals=self.store.read(ordinal,0,with_signals=True)
            valid=native.center.qualify_cell(saved,signals,tuple(cell));self.new_groups+=not cached
            self.records.append({'event_id':ordinal,'cell':list(cell),'position_mm':list(xyz),'qualified':valid,
                                 'reused_saved_group':cached,'elapsed_seconds':time.perf_counter()-begun,'input_sha256':digest})
            W.write(self.output/'forward-progress.json',{'groups':self.records,'new_groups':self.new_groups})
            self.monitor.sample()
            if not valid:
                self.unavailable[key]=self.records[-1]
                raise NativePointUnavailable(self.records[-1])
            self.cache[key]=pulse.prepare_native(signals,self.channels,terminal_complete=True)
        time_ns=SAMPLE_NS-float(onset);voltage=np.zeros((34,len(time_ns)));active=time_ns>=0
        voltage[:,active]=pulse._sample_pulse(self.cache[key],time_ns[active])/native.ENERGY_KEV
        return voltage


def run_prefix(output):
    output,plan,request=checked(output)
    if (output/'COMPLETE.json').exists():
        result=W.read(output/'COMPLETE.json')
        W.require(result['plan_sha256']==W.sha(output/'plan.json') and all(W.sha(output/ref)==h for ref,h in result['artifacts'].items()),'Completed native prefix changed.')
        return result
    with np.load(W.ROOT/plan['input_binding']['adc-windows.npz']['ref'],allow_pickle=False) as windows:
        observed=windows[str(plan['observation_id'])]*digital._LSB_V
    begun=time.perf_counter();monitor=Monitor(output);monitor.data['available_memory_before_worker_bytes']=available_memory()
    worker=native.response.ResidentWorker(output/'native-request.json',output/'native-spool');store=None
    try:
        with monitor:
            started=time.perf_counter();ready=worker.start();load_seconds=time.perf_counter()-started
            monitor.pids['native']=worker.process.pid;monitor.sample()
            actual=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
            W.require(actual==plan['native_response_identity'] and ready['new_field_solve'] is False and
                ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
                ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
                all(ready['source_code_sha256'].get(k)==v for k,v in actual['source_sha256'].items()),'Forward worker and original ADC native identity differ.')
            W.write(output/'native-ready.json',ready)
            path=output/'native.sqlite';store=storage.Store(path,{'plan_sha256':W.sha(output/'plan.json')},create=not path.exists())
            response=NativeResponse(worker,store,ready['channels'],output,monitor)
            result=local_prefix(plan['parameters'],plan['cells'],observed,response,plan['bounds'])
            W.require(list(store.keys())==[(i,0) for i in range(len(response.cache))],'Forward native evaluation census changed.')
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:store.seal({'plan_sha256':W.sha(output/'plan.json'),'groups':response.records})
            store.close();store=None
        result.update(kind=KIND,plan_sha256=W.sha(output/'plan.json'),observation_id=plan['observation_id'],cells=plan['cells'],
            initial_interpolated_weighted_residual_rms=plan['initial_interpolated_weighted_residual_rms'],
            worker_load_seconds=load_seconds,elapsed_seconds=time.perf_counter()-begun,native_groups=len(response.cache),
            new_native_groups=response.new_groups,position_difference_convergence='Unverified .02mm central-difference prefix; no covariance or convergence claim.',
            artifacts={ref:W.sha(output/ref) for ref in ('native.sqlite','native-ready.json','forward-progress.json')})
        native.mixed.candidates.write_new(output/'COMPLETE.json',result);return result
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'error':str(error),'type':type(error).__name__})+'\n')
        raise
    finally:
        if store is not None:store.close()
        worker.close();W.write(output/'resources.json',monitor.data)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','run-prefix'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--source',type=Path)
    parser.add_argument('--observation-id',type=int,default=16);parser.add_argument('--fit-name',default='blind-fits-cubic');args=parser.parse_args()
    result=prepare(args.output,args.source,observation_id=args.observation_id,fit_name=args.fit_name) if args.stage=='prepare' else run_prefix(args.output)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
