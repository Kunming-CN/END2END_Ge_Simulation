"""Supported-region GeGI ADC-only position, energy and common-onset fitting.

Truth is written only by the independent injection stage and read only by score.
The fit interface accepts measured ADC windows and strip energies, never truth.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
from itertools import combinations, product, permutations
import json
import math
from pathlib import Path
import time

import numpy as np
from scipy.optimize import least_squares
from scipy.interpolate import CubicSpline, RegularGridInterpolator
from scipy.stats import chi2

import gegi_blind_native as native
import gegi_calibration_admission as admission
import gegi_digital_readout as digital
import gegi_joint_calibration as calibration
import gegi_joint_two_site as joint
import gegi_pulse_stream as pulse
from gegi_resource_monitor import Monitor
import scenario_workflow as W

KIND = 'gegi_blind_position_fit_v1'
SIGMA_V = math.sqrt(joint.NOISE_RMS_V**2+digital._LSB_V**2/12)
MODEL_P_MIN = 1e-6
PARAMETER_UNITS = ('pitch', 'pitch', 'mm', 'keV')
SOURCE_SHA256 = W.sha(__file__)


@dataclass(frozen=True)
class DirectTemplate(joint.Template):
    direct_axes: tuple = ()
    direct_v_per_keV: np.ndarray | None = None
    direct_interpolation: str = 'linear'


def waveform_model(template):
    if isinstance(template,DirectTemplate):
        if template.direct_interpolation=='cubic_tensor':
            x,y,z=template.direct_axes
            W.require(len(x)>=3 and len(y)>=3 and len(z)>=4,'Tensor cubic interpolation requires supported lateral/depth nodes.')
            xbasis=CubicSpline(x,np.eye(len(x)),axis=0)
            ybasis=CubicSpline(y,np.eye(len(y)),axis=0)
            depth=CubicSpline(z,template.direct_v_per_keV,axis=2)
            def model(xyz):
                a,b,c=xyz
                return np.einsum('i,j,ijct->ct',xbasis(a),ybasis(b),depth(c),optimize=True)
            return model
        if template.direct_interpolation=='quadratic_xy_cubic_depth':
            x,y,z=template.direct_axes
            W.require(len(x)==len(y)==3 and len(z)>=4,'Quadratic lateral interpolation requires exactly three nodes per lateral axis.')
            xi=np.linalg.inv(np.vander(x/.4,3,increasing=True));yi=np.linalg.inv(np.vander(y/.4,3,increasing=True))
            coefficients=np.einsum('ai,bj,ijzct->abzct',xi,yi,template.direct_v_per_keV,optimize=True)
            depth=CubicSpline(z,coefficients,axis=2)
            def model(xyz):
                a,b,c=xyz;return np.einsum('i,j,ijct->ct',np.array([1,a/.4,(a/.4)**2]),np.array([1,b/.4,(b/.4)**2]),depth(c),optimize=True)
            return model
        model=RegularGridInterpolator(template.direct_axes,template.direct_v_per_keV)
        return lambda xyz:model(tuple(xyz))
    center,lateral=joint._interpolators([template],slice(None),(True,))[0]
    return lambda xyz:center([xyz[2]])[0]+lateral(tuple(xyz))


def write_gzip(path, value):
    with gzip.open(path, 'xt', encoding='utf-8') as stream:
        json.dump(value,stream,allow_nan=False,separators=(',',':'))


def read_gzip(path):
    with gzip.open(path,'rt',encoding='utf-8') as stream:return json.load(stream)


def load_bank(output, direct_grid=None, interpolation='linear'):
    output=Path(output);_,plan,_=native.checked_plan(output)
    manifest,templates,content_sha,archive_sha=calibration.load(W.ROOT/plan['center_calibration']['ref'])
    _,templates,_,_=calibration.load_lateral(output/'gegi-lateral-calibration.npz',manifest,templates,content_sha,archive_sha)
    if direct_grid is not None:
        with np.load(direct_grid,allow_pickle=False) as archive:
            direct=json.loads(archive['manifest_utf8'].tobytes());values=archive['direct_v_per_keV']
        W.require(direct['center_sha256']==archive_sha and direct['native_response_identity']==manifest['native_response_identity'] and
                  native.storage.sha(values)==direct['values_sha256'] and np.isfinite(values).all(),
                  'Direct lattice calibration identity or samples changed.')
        axes=tuple(np.asarray(a) for a in direct['axes'])
        W.require(values.shape==(len(direct['cells']),*[len(a) for a in axes],34,len(joint.VOLTAGE_NS)) and
                  all(np.all(np.diff(a)>0) for a in axes),'Direct lattice axes or channel dimensions differ.')
        for cell,grid in zip(direct['cells'],values,strict=True):
            cell=tuple(cell);base=templates[cell]
            templates[cell]=DirectTemplate(base.cell,base.origin_mm,base.pitch_mm,base.center_v_per_keV,
                                          base.lateral_correction_v_per_keV,axes,grid,interpolation)
    return manifest,templates


def export_refinement(output, refinement):
    """Merge complete saved training nodes, preserving the original ADC controls."""
    output=Path(output);refinement,plan,_=native.checked_plan(refinement)
    center_path=W.ROOT/plan['center_calibration']['ref'];manifest,templates,_,center_sha=calibration.load(center_path)
    fractions=plan['target_axes']['xy_pitch'];depths=plan['target_axes']['depth_mm'];axes=(fractions,fractions,depths)
    grids={cell:{} for cell in native.CELLS};bindings=[]
    sources=[W.ROOT/b['ref'] for b in plan['retained_native_sources']]+[refinement]
    for source in sources:
        source,source_plan,request=native.checked_plan(source);complete=W.read(source/'native-complete.json')
        W.require(complete['plan_sha256']==W.sha(source/'plan.json') and
                  all(W.sha(source/ref)==h for ref,h in complete['artifacts'].items()) and
                  complete['native_response_identity']==manifest['native_response_identity'], 'Refined native records changed.')
        admission.admit_center_native(request,manifest,field_precision_bits=manifest['identity']['field_precision_bits'])
        bindings.append({'ref':source.relative_to(W.ROOT).as_posix(),'complete_sha256':W.sha(source/'native-complete.json')})
        store=native.open_store(source)
        try:
            for record in complete['records']:
                if record['role']!='training':continue
                cell=tuple(record['cell']);xyz=tuple(record['coordinates'])
                if not all(v in axis for v,axis in zip(xyz,axes,strict=True)):continue
                saved,signals=store.read(record['event_id'],0,with_signals=True)
                if not native.center.qualify_cell(saved,signals,cell):continue
                direct=pulse._sample_pulse(pulse.prepare_native(signals,manifest['channels'],terminal_complete=True),joint.VOLTAGE_NS)/native.ENERGY_KEV
                W.require(xyz not in grids[cell] or np.array_equal(grids[cell][xyz],direct),'Overlapping direct native nodes differ.')
                grids[cell][xyz]=direct
        finally:store.close()
    values=[]
    for cell in native.CELLS:
        for z in depths:grids[cell][(0.,0.,z)]=templates[cell].center_v_per_keV[int(z-joint.DEPTH_MM[0])]
        W.require(set(product(*axes))<=set(grids[cell]),'Direct lattice retains unavailable training nodes.')
        values.append(np.stack([grids[cell][xyz] for xyz in product(*axes)]).reshape(*[len(a) for a in axes],34,len(joint.VOLTAGE_NS)))
    values=np.asarray(values,dtype='<f8',order='C')
    direct={'kind':'gegi_blind_direct_lattice_v1','axes':axes,'cells':native.CELLS,'center_sha256':center_sha,
            'native_response_identity':manifest['native_response_identity'],'values_sha256':native.storage.sha(values),
            'sources':bindings,'units':'V/keV; x/y fractions of strip pitch, z mm; all34, analog time ns'}
    path=refinement/'gegi-direct-lattice.npz'
    with path.open('xb') as stream:np.savez_compressed(stream,manifest_utf8=np.frombuffer(native.storage.encoded(direct),dtype=np.uint8),direct_v_per_keV=values)
    return {'path':path.relative_to(W.ROOT).as_posix(),'sha256':W.sha(path),'training_nodes_including_reused_centers':int(np.prod(values.shape[:4]))}


def export(output):
    output,plan,request=native.checked_plan(output);complete=W.read(output/'native-complete.json')
    W.require(complete['plan_sha256']==W.sha(output/'plan.json') and all(W.sha(output/ref)==h for ref,h in complete['artifacts'].items()),
              'Completed direct native inputs changed.')
    center_path=W.ROOT/plan['center_calibration']['ref']
    manifest,templates,content_sha,archive_sha=calibration.load(center_path)
    admission.admit_center_native(request,manifest,field_precision_bits=manifest['identity']['field_precision_bits'])
    W.require(complete['native_response_identity']==manifest['native_response_identity'],'Direct and center native identities differ.')
    corrections={cell:np.zeros(calibration.LATERAL_SHAPE,dtype='<f8') for cell in native.CELLS}
    unavailable=set();store=native.open_store(output)
    try:
        for record in complete['records']:
            if record['role']!='training':continue
            cell=tuple(record['cell']);x,y,z=record['coordinates']
            saved,signals=store.read(record['event_id'],0,with_signals=True)
            if not native.center.qualify_cell(saved,signals,cell):unavailable.add(cell);continue
            direct=pulse._sample_pulse(pulse.prepare_native(signals,manifest['channels'],terminal_complete=True),joint.VOLTAGE_NS)/native.ENERGY_KEV
            center=templates[cell].center_v_per_keV[int(z-joint.DEPTH_MM[0])]
            corrections[cell][native.FRACTIONS.index(x),native.FRACTIONS.index(y),native.DEPTHS.index(z)]=direct-center
    finally:store.close()
    corrections={cell:grid for cell,grid in corrections.items() if cell not in unavailable}
    path=output/'gegi-lateral-calibration.npz'
    if not path.exists():
        calibration.save_lateral(path,center_manifest=manifest,center_content_sha=content_sha,center_archive_sha=archive_sha,
            corrections=corrections,provenance={'native_plan_sha256':W.sha(output/'plan.json'),
            'native_sqlite_sha256':W.sha(output/'native.sqlite'),'scope':plan['scope']})
    _,loaded,_,_=calibration.load_lateral(path,manifest,templates,content_sha,archive_sha)
    W.require(all(np.array_equal(loaded[cell].lateral_correction_v_per_keV,grid) for cell,grid in corrections.items()),'Export changed direct lateral samples.')
    result={'kind':'gegi_blind_lateral_export_v1','supported_cells':[list(c) for c in corrections],
            'unavailable_cells':[list(c) for c in sorted(unavailable)],'native_groups':complete['counts'],
            'lateral_sha256':W.sha(path),'center_sha256':archive_sha,'all_contact_ids':list(digital.CONTACT_IDS)}
    W.write(output/'lateral-export.json',result);return result


def acquire_controls(output):
    """Generate complete real ADC acquisitions. The fitter cannot access this truth."""
    output,plan,_=native.checked_plan(output)
    if (output/'adc-complete.json').exists():
        complete=W.read(output/'adc-complete.json')
        W.require(all(W.sha(output/ref)==digest for ref,digest in complete['artifacts'].items()),'Completed ADC control artifacts changed.')
        return complete
    manifest,_=load_bank(output)
    complete=W.read(output/'native-complete.json');holdouts=[r for r in complete['records'] if r['role']=='holdout']
    by_key={(tuple(r['cell']),tuple(r['coordinates'])):r for r in holdouts}
    store=native.open_store(output); prepared={}
    try:
        for row in holdouts:
            saved,signals=store.read(row['event_id'],0,with_signals=True)
            if native.center.qualify_cell(saved,signals,tuple(row['cell'])):
                prepared[row['event_id']]=pulse.prepare_native(signals,manifest['channels'],terminal_complete=True)
    finally:store.close()
    cases=[]
    for i,row in enumerate(holdouts):cases.append(('single',[(row,240.+30.*i)]))
    # Both sparse 2x2 pairings are directly supported; shared-strip alternatives
    # use measured marginal strip charges, without receiving these allocations.
    for coord in native.CONTROL_POINTS:
        cases.append(('ordinary_two_site',[(by_key[(native.CONTROL_CELLS[0],coord)],180.),(by_key[(native.CONTROL_CELLS[2],coord)],420.)]))
        cases.append(('shared_y',[(by_key[(native.CONTROL_CELLS[0],coord)],170.),(by_key[(native.CONTROL_CELLS[1],coord)],390.)]))
        cases.append(('shared_x',[(by_key[(native.CONTROL_CELLS[2],coord)],150.),(by_key[(native.CONTROL_CELLS[3],coord)],450.)]))
    observations=[];truth=[];windows={};receipts=[]
    for case_id,(label,sites) in enumerate(cases):
        for realization,phase in enumerate((.7,13.1)):
            observation_id=len(truth);onset=117.3;noise_seed=2026120100+observation_id
            actual={'observation_id':observation_id,'case_id':case_id,'realization':realization,'case_class':label,
                    'onset_ns':onset,'phase_ns':phase,'noise_seed':noise_seed,
                    'sites':[{'native_event_id':r['event_id'],'cell':r['cell'],'position_mm':r['position_mm'],'energy_keV':energy} for r,energy in sites]}
            truth.append(actual)
            if any(r['event_id'] not in prepared for r,_ in sites):
                observations.append({'observation_id':observation_id,'status':'unknown_native_response'});continue
            time_ns,codes=pulse.acquire([(prepared[r['event_id']],onset,energy/native.ENERGY_KEV) for r,energy in sites],
                                       phase_ns=phase,noise_seed=noise_seed,window_end_ns=6000.)
            found=pulse.reconstruct(time_ns,codes,channels=manifest['channels'])
            receipts.append({'observation_id':observation_id,'events':found,'adc_codes_sha256':native.storage.sha(np.asarray(codes,dtype='<i4'))})
            if len(found['events'])!=1 or found['saturated_contact_ids']:
                observations.append({'observation_id':observation_id,'status':'unknown_trigger_multiplicity_or_saturation',
                                     'trigger_count':len(found['events']),'readout_flags':found['flags']});continue
            event=found['events'][0];trigger=int(np.argmin(np.abs(time_ns-event['trigger_time_ns'])))
            indices=trigger+np.arange(-joint.TRIGGER_INDEX,len(joint.SAMPLE_NS)-joint.TRIGGER_INDEX)
            if indices[0]<0 or indices[-1]>=codes.shape[1]:
                observations.append({'observation_id':observation_id,'status':'unknown_adc_window'});continue
            measured=[{'contact_id':r['contact_id'],'slow_energy_keV':r['slow_energy_keV'],'flags':r['flags']}
                      for r in event['channels'] if r['slow_energy_keV'] is not None and r['slow_energy_keV']>=5. and r['contact_id'] not in (17,34)]
            windows[str(observation_id)]=np.asarray(codes[:,indices],dtype='<i4')
            observations.append({'observation_id':observation_id,'status':'measured','trigger_time_ns':event['trigger_time_ns'],
                                 'measured_collectors':measured,'readout_flags':event['flags']})
    payload={'kind':'gegi_blind_position_observations_v1','native_response_identity':complete['native_response_identity'],
             'center_calibration_sha256':plan['center_calibration']['sha256'],'lateral_calibration_sha256':W.sha(output/'gegi-lateral-calibration.npz'),
             'observations':observations,'noise_rms_V':joint.NOISE_RMS_V,'digital_profile_sha256':digital.PROFILE_SHA256,
             'digital_timing_sha256':digital.TIMING_SHA256}
    write_gzip(output/'observations.json.gz',payload)
    with (output/'adc-windows.npz').open('xb') as stream:np.savez_compressed(stream,**windows)
    write_gzip(output/'readout-receipts.json.gz',receipts);W.write(output/'truth-score-only.json',truth)
    result={'requested':len(truth),'measured':len(windows),'independent_positions':len(holdouts),
            'physical_cases':len(cases),'conditional_realizations_per_case':2,
            'observation_status':dict(Counter(row['status'] for row in observations)),
            'artifacts':{ref:W.sha(output/ref) for ref in ('observations.json.gz','adc-windows.npz','truth-score-only.json','readout-receipts.json.gz')}}
    W.write(output/'adc-complete.json',result);return result


def measured_hypotheses(collectors):
    """Single/two-site sparse cells from measured collector support alone."""
    if not collectors:return []
    if (len({r['contact_id'] for r in collectors})!=len(collectors) or
            any(type(r['contact_id']) is not int or r['contact_id'] not in digital.CONTACT_IDS or r['contact_id'] in (17,34) or
                type(r['slow_energy_keV']) not in (int,float) or not np.isfinite(r['slow_energy_keV']) or r['slow_energy_keV']<5.
                for r in collectors)):
        raise ValueError('Use distinct measured collecting strips with finite slow energy at least 5 keV.')
    values={r['contact_id']:r['slow_energy_keV'] for r in collectors}
    xs=sorted(cid for cid in values if 1<=cid<=16);ys=sorted(cid for cid in values if 18<=cid<=33)
    if not xs or not ys or len(xs)>2 or len(ys)>2:return []
    corners=tuple(product(xs,ys));required=set(xs+ys); hypotheses=[]
    for n in (1,2):
        for cells in combinations(corners,n):
            if set(cid for cell in cells for cid in cell)!=required:continue
            matrix=np.asarray([[float(cid in cell) for cell in cells] for cid in sorted(required)])
            energies=np.linalg.lstsq(matrix,np.asarray([values[cid] for cid in sorted(required)]),rcond=None)[0]
            if np.all(energies>0):hypotheses.append((cells,energies))
    return hypotheses


def _project_tail(value):
    decay=np.exp(-joint.SAMPLE_NS/digital._TAU)
    return value-(value@decay/(decay@decay))[:,None]*decay


def fit_observation(volts, collectors, templates):
    """Fit only ADC observables. All site energies and onset remain parameters."""
    joint._check_adc(volts)
    hypotheses=measured_hypotheses(collectors);solutions=[];missing=[];failures=[]
    for cells,energy_seed in hypotheses:
        if any(cell not in templates or templates[cell].lateral_correction_v_per_keV is None for cell in cells):
            missing.append([list(cell) for cell in cells]);continue
        n=len(cells);models=[waveform_model(templates[cell]) for cell in cells]
        emax=max(50.,float(sum(r['slow_energy_keV'] for r in collectors))*1.5)
        lower=[v for _ in cells for v in (-.4,-.4,-5.,.01)]+[-40.]
        upper=[v for _ in cells for v in (.4,.4,5.,emax)]+[20.]
        scales=np.asarray([v for _ in cells for v in (.4,.4,5.,max(20.,emax/3.))]+[20.])
        def predict(point):
            analog=sum(energy*model((x,y,z))
                       for (x,y,z,energy),model in zip(point[:-1].reshape(n,4),models,strict=True))
            return joint.shifted_samples(analog,point[-1])
        def residual(point):return (_project_tail(predict(point)-volts)/SIGMA_V).ravel()
        grid=[]
        for zs,onset in product(product((-4.,0.,4.),repeat=n),(-15.,5.)):
            grid.append(np.asarray([v for z,energy in zip(zs,energy_seed,strict=True) for v in (0.,0.,z,energy)]+[onset]))
        starts=sorted(grid,key=lambda p:np.linalg.norm(residual(p)))[:3]
        # A lateral start on each side prevents a center-only optimizer seed from
        # concealing a distinct lateral basin. No true position is available.
        for sign in (-1.,1.):
            point=starts[0].copy();point[0]=.25*sign;point[1]=-.25*sign;starts.append(point)
        fits=[least_squares(residual,start,bounds=(lower,upper),x_scale=scales,
                            max_nfev=120,ftol=1e-8,xtol=1e-8,gtol=1e-8) for start in starts]
        best=min(fits,key=lambda f:f.cost)
        near=[f for f in fits if 2*(f.cost-best.cost)<=chi2.ppf(.95,len(best.x))]
        distinct=[]
        for result in sorted(near,key=lambda f:f.cost):
            if any(np.linalg.norm((result.x-other.x)/scales)<1e-3 for other in distinct):continue
            distinct.append(result)
        for result in distinct:
            point=result.x;site=point[:-1].reshape(n,4);names=[f'{axis}{i+1}_{unit}' for i in range(n)
                  for axis,unit in zip(('x','y','z','energy'),PARAMETER_UNITS,strict=True)]+['onset_ns']
            singular=np.linalg.svd(result.jac*scales,compute_uv=False)
            rank=int(np.linalg.matrix_rank(result.jac*scales));boundary=[name for name,v,lo,hi in zip(names,point,lower,upper,strict=True) if min(v-lo,hi-v)<1e-4]
            covariance=np.linalg.inv(result.jac.T@result.jac) if rank==len(point) else None
            dof=len(result.fun)-34-len(point);p=float(chi2.sf(2*result.cost,dof))
            positions=[[templates[cell].origin_mm[0]+s[0]*templates[cell].pitch_mm,
                        templates[cell].origin_mm[1]+s[1]*templates[cell].pitch_mm,s[2]] for cell,s in zip(cells,site,strict=True)]
            # Propagate pitch fractions to a physical joint vector ordered
            # x,y,z,E for each site, then common onset.
            conversion=np.asarray([v for cell in cells for v in (templates[cell].pitch_mm,templates[cell].pitch_mm,1.,1.)]+[1.])
            physical_covariance=None if covariance is None else covariance*conversion[:,None]*conversion[None,:]
            position_indices=[4*i+j for i in range(n) for j in range(3)]
            position_covariance=None if physical_covariance is None else physical_covariance[np.ix_(position_indices,position_indices)].tolist()
            solutions.append({'cells':[list(cell) for cell in cells],'positions_mm':positions,'energies_keV':site[:,3].tolist(),
                'onset_relative_to_trigger_ns':float(point[-1]),'parameters':point.tolist(),'parameter_names':names,
                'physical_parameter_names':[name.replace('_pitch','_mm') for name in names],
                'joint_covariance':None if physical_covariance is None else physical_covariance.tolist(),
                'position_covariance_mm2':position_covariance,
                'covariance_scope':'Conditional local linearization with nominal pre-ADC noise and quantization; excludes template interpolation error and alternate topology/modes.',
                'local_covariance_status':'rank_deficient' if covariance is None else 'boundary_conditional' if boundary else 'local_linearized',
                'objective_chi2':float(2*result.cost),'dof':dof,'nominal_noise_p_value':p,'weighted_residual_rms':float(np.sqrt(np.mean(result.fun**2))),
                'model_compatible':p>=MODEL_P_MIN,'boundaries':boundary,'optimizer_success':bool(result.success),
                'scaled_jacobian_singular_values':singular.tolist(),'optimizer_starts':len(fits)})
        if not best.success:failures.append({'cells':[list(c) for c in cells],'message':best.message})
    if not solutions:return {'status':'unknown_unsupported_topology' if missing else 'unknown_measured_topology','alternatives':[],'missing_hypotheses':missing}
    solutions.sort(key=lambda r:r['objective_chi2']);best=solutions[0]
    retained=[r for r in solutions if r['objective_chi2']-best['objective_chi2']<=chi2.ppf(.95,len(r['parameters']))]
    weights=np.exp(-.5*np.asarray([r['objective_chi2']-best['objective_chi2'] for r in retained]));weights/=weights.sum()
    for row,weight in zip(retained,weights,strict=True):row['weight']=float(weight)
    status=('unknown_incomplete_topology_support' if missing else 'unknown_optimizer' if not best['optimizer_success'] else
            'unknown_model_incompatible' if not best['model_compatible'] else 'ambiguous' if len(retained)>1 or best['joint_covariance'] is None else 'fitted')
    return {'kind':KIND,'status':status,'alternatives':retained,'missing_hypotheses':missing,
            'evaluated_hypotheses':len(hypotheses),'optimizer_failures':failures,
            'hypothesis_scope':'Single or two deposits in distinct cells matching measured strip support. Repeated interactions within one cell and more than two deposits are outside this fit model.',
            'ambiguity_scope':'Discrete retained modes use relative waveform likelihood weights; these are not calibrated posterior probabilities.'}


def fit_controls(output, direct_grid=None, fit_name='blind-fits', interpolation='linear'):
    output=Path(output);adc_complete=W.read(output/'adc-complete.json')
    W.require(all(W.sha(output/ref)==adc_complete['artifacts'][ref] for ref in ('observations.json.gz','adc-windows.npz')),
              'Retained measured ADC inputs changed.')
    manifest,templates=load_bank(output,direct_grid,interpolation);observed=read_gzip(output/'observations.json.gz')
    W.require(observed['native_response_identity']==manifest['native_response_identity'] and
              observed['center_calibration_sha256']==W.sha(W.ROOT/native.checked_plan(output)[1]['center_calibration']['ref']) and
              observed['lateral_calibration_sha256']==W.sha(output/'gegi-lateral-calibration.npz'), 'ADC inputs and position bank differ.')
    path=output/(fit_name+'.json.gz');rows=[];begun=time.perf_counter()
    with np.load(output/'adc-windows.npz',allow_pickle=False) as windows,Monitor(output) as monitor:
        for row in observed['observations']:
            result=({'status':row['status'],'alternatives':[]} if row['status']!='measured' else
                    fit_observation(windows[str(row['observation_id'])]*digital._LSB_V,row['measured_collectors'],templates))
            rows.append({'observation_id':row['observation_id'],**result});W.write(output/'fit-progress.json',{'completed':len(rows),'requested':len(observed['observations']),'status_counts':dict(Counter(r['status'] for r in rows))})
    result={'kind':KIND,'fits':rows,'elapsed_seconds':time.perf_counter()-begun,
            'input_sha256':{ref:W.sha(output/ref) for ref in ('observations.json.gz','adc-windows.npz','gegi-lateral-calibration.npz')},
            'source_sha256':SOURCE_SHA256,'status_counts':dict(Counter(row['status'] for row in rows))}
    result['interpolation']=interpolation
    result['uncertainty_assumptions']={'independent_pre_ADC_noise_rms_V':joint.NOISE_RMS_V,
        'adc_lsb_V':digital._LSB_V,'quantization_variance_model_V2':digital._LSB_V**2/12,
        'combined_sigma_V':SIGMA_V,'nominal_model_compatibility_p_min':MODEL_P_MIN,
        'per_contact_free_decay_nuisance':'Orthogonal least-squares projection; 34 nuisance parameters removed from chi-square degrees of freedom.',
        'scope':'Nominal white Gaussian pre-ADC noise plus uniform quantization approximation. Local covariance excludes template interpolation discrepancy, alternative topology and modes; no experimental resolution or calibrated confidence statement.'}
    if direct_grid is not None:result['direct_grid']={'ref':Path(direct_grid).resolve().relative_to(W.ROOT).as_posix(),'sha256':W.sha(direct_grid)}
    write_gzip(path,result);W.write(output/(fit_name+'-resources.json'),monitor.data);return {k:v for k,v in result.items() if k!='fits'}


def score_controls(output, fit_name='blind-fits'):
    output=Path(output);truth=W.read(output/'truth-score-only.json');fitted=read_gzip(output/(fit_name+'.json.gz'))
    measured=read_gzip(output/'observations.json.gz');obs={r['observation_id']:r for r in measured['observations']};rows=[]
    for actual,fit in zip(truth,fitted['fits'],strict=True):
        W.require(actual['observation_id']==fit['observation_id'],'Fit and truth identities differ.')
        row={'observation_id':fit['observation_id'],'case_id':actual['case_id'],'realization':actual['realization'],
             'case_class':actual['case_class'],'status':fit['status'],'position_error_mm':None,'energy_error_keV':None,'onset_error_ns':None}
        if fit['alternatives']:
            best=fit['alternatives'][0];target=actual['sites'];n=len(target)
            if len(best['positions_mm'])==n:
                order=min(permutations(range(n)),key=lambda p:sum(np.linalg.norm(np.asarray(best['positions_mm'][j])-target[k]['position_mm']) for j,k in enumerate(p)))
                row.update(position_error_mm=[(np.asarray(position)-target[k]['position_mm']).tolist() for position,k in zip(best['positions_mm'],order,strict=True)],
                    native_event_ids=[target[k]['native_event_id'] for k in order],
                    energy_error_keV=[energy-target[k]['energy_keV'] for energy,k in zip(best['energies_keV'],order,strict=True)],
                    onset_error_ns=best['onset_relative_to_trigger_ns']-(actual['onset_ns']-obs[fit['observation_id']]['trigger_time_ns']),
                    nominal_noise_p_value=best['nominal_noise_p_value'],topology_correct=all(best['cells'][j]==target[k]['cell'] for j,k in enumerate(order)))
        rows.append(row)
    error=np.asarray([v for row in rows if row['position_error_mm'] is not None for v in row['position_error_mm']])
    by_position=[]
    for eid in sorted({site['native_event_id'] for actual in truth for site in actual['sites']}):
        relevant=[(actual,row) for actual,row in zip(truth,rows,strict=True) if any(s['native_event_id']==eid for s in actual['sites'])]
        error_rows=[row['position_error_mm'][row['native_event_ids'].index(eid)] for _,row in relevant
                    if row['position_error_mm'] is not None and eid in row['native_event_ids']]
        array=np.asarray(error_rows)
        by_position.append({'native_event_id':eid,'conditional_site_observations':len(relevant),
            'status_counts':dict(Counter(row['status'] for _,row in relevant)),
            'bias_xyz_mm':array.mean(axis=0).tolist() if len(array) else None,
            'rms_3d_error_mm':float(np.sqrt(np.mean(np.sum(array**2,axis=1)))) if len(array) else None,
            'radial_error_quantiles_mm':dict(zip(('50','90','95','100'),np.quantile(np.linalg.norm(array,axis=1),(.5,.9,.95,1.)).tolist(),strict=True)) if len(array) else None})
    by_class=[]
    for label in sorted({r['case_class'] for r in rows}):
        selected=[r for r in rows if r['case_class']==label]
        array=np.asarray([v for r in selected if r['position_error_mm'] is not None for v in r['position_error_mm']])
        by_class.append({'case_class':label,'observations':len(selected),'status_counts':dict(Counter(r['status'] for r in selected)),
            'rms_3d_error_mm':float(np.sqrt(np.mean(np.sum(array**2,axis=1)))) if len(array) else None})
    result={'kind':'gegi_blind_position_acceptance_v1','requested_observations':len(truth),
            'independent_native_positions':len({site['native_event_id'] for actual in truth for site in actual['sites']}),
            'physical_cases':len({r['case_id'] for r in truth}),'status_counts':fitted['status_counts'],
            'scored_site_observations':len(error),'bias_xyz_mm':error.mean(axis=0).tolist() if len(error) else None,
            'rms_3d_error_mm':float(np.sqrt(np.mean(np.sum(error**2,axis=1)))) if len(error) else None,
            'radial_error_quantiles_mm':dict(zip(('50','90','95','100'),np.quantile(np.linalg.norm(error,axis=1),(.5,.9,.95,1.)).tolist(),strict=True)) if len(error) else None,
            'by_independent_position':by_position,'by_case_class':by_class,
            'records':rows,'scope':f"{len(by_position)} independent off-grid native positions. Repeated noise/ADC phases and site combinations are conditional controls. Errors include retained best fits of unknown/incompatible cases and are not experimental resolution or calibrated interval coverage.",
            'fit_sha256':W.sha(output/(fit_name+'.json.gz')),'truth_sha256':W.sha(output/'truth-score-only.json')}
    W.write(output/('acceptance.json' if fit_name=='blind-fits' else fit_name+'-acceptance.json'),result);return {k:v for k,v in result.items() if k!='records'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('export','export-refinement','acquire','fit','score'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--refinement',type=Path)
    parser.add_argument('--direct-grid',type=Path);parser.add_argument('--fit-name',default='blind-fits')
    parser.add_argument('--interpolation',choices=('linear','quadratic_xy_cubic_depth','cubic_tensor'),default='linear');args=parser.parse_args()
    W.require(Path(args.fit_name).name==args.fit_name,'Use a plain fit receipt name.')
    if args.stage=='fit':result=fit_controls(args.output,args.direct_grid,args.fit_name,args.interpolation)
    elif args.stage=='score':result=score_controls(args.output,args.fit_name)
    elif args.stage=='export-refinement':result=export_refinement(args.output,args.refinement)
    else:result={'export':export,'acquire':acquire_controls}[args.stage](args.output)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
