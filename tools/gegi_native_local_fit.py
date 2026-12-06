"""Continue two retained local native fits with one resident worker.

Old response stores are read-only. Run uses Windows NumPy; finalize reuses the
locked SciPy environment after the native worker exits. No truth is read.
"""
from __future__ import annotations
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import time

import numpy as np

import gegi_native_forward_refinement as F

W=F.W
KIND='gegi_continuous_native_local_fit_v1'
DEFAULT_CONFIG={'max_steps':3,'scaled_gradient_inf_tol':1e-3,'relative_chi2_tol':1e-6,'scaled_step_tol':1e-3}
CENTER_INITIALIZATION_CONFIG={**DEFAULT_CONFIG,'max_steps':32,'step_solver':'bounded_active_set'}


def scales_for(cells):
    return np.asarray([v for _ in cells for v in (.25,.25,.25,10.)]+[2.])


def checked_config(config):
    W.require(type(config['max_steps']) is int and config['max_steps']>=0 and all(
        type(config[key]) in (int,float) and np.isfinite(config[key]) and config[key]>0 for key in DEFAULT_CONFIG if key!='max_steps'),
        'Use a nonnegative configurable step count and finite positive numerical tolerances.')
    W.require(config.get('step_solver','unconstrained') in ('unconstrained','bounded_active_set'),
              'Select the explicitly declared native step solver.')
    return config


def solve_case(parameters,cells,observed,response,bounds,config,on_iteration=lambda rows:None):
    """Reuse the existing one-step solver; keep numerical stopping separate."""
    checked_config(config);point=np.asarray(parameters,dtype=float);scales=scales_for(cells);history=[]
    use_bounds=config.get('step_solver','unconstrained')=='bounded_active_set'
    if use_bounds:
        import gegi_bounded_gauss_newton as bounded
    def gradient_info(point,jacobian,residual):
        raw=(jacobian*scales).T@residual;norm=float(np.max(np.abs(raw)))
        projected=bounded.projected_gradient(point,raw,*bounds,scales) if use_bounds else None
        return norm,projected
    status='stopped_max_steps';reason='configured_max_steps_exhausted'
    for index in range(config['max_steps']):
        before=point.copy();residual,jacobian=F.linearize(point,cells,observed,response)
        gradient,projected=gradient_info(point,jacobian,residual)
        stopping_gradient=projected['inf_norm'] if use_bounds else gradient
        initial_chi2=float(residual@residual)
        if stopping_gradient<=config['scaled_gradient_inf_tol']:
            history.append({'step_index':index,'accepted':False,'evaluation_only':True,
                'parameters_before':before.tolist(),'parameters_after':point.tolist(),'native_chi2_before':initial_chi2,
                'native_chi2_after':initial_chi2,'scaled_gradient_inf_before':gradient,'scaled_gradient_inf_after':gradient,
                'stop_reason':'scaled_gradient_tolerance_met','trials':[]})
            if use_bounds:
                history[-1].update(projected_scaled_gradient_inf_before=stopping_gradient,
                    projected_scaled_gradient_inf_after=stopping_gradient,projected_gradient=projected,
                    stop_reason='projected_scaled_gradient_tolerance_met')
            status='numerical_converged';reason=history[-1]['stop_reason'];on_iteration(history);break
        result=(F.local_prefix(point,cells,observed,response,bounds,step_solver='bounded_active_set') if use_bounds
                else F.local_prefix(point,cells,observed,response,bounds))
        row={'step_index':index,'parameters_before':before.tolist(),'scaled_gradient_inf_before':gradient,
             'native_chi2_before':initial_chi2,'native_step_status':result['status'],'trials':result['trials'],
             'accepted':result['status']=='native_step_decreased'}
        if use_bounds:
            row.update(projected_scaled_gradient_inf_before=stopping_gradient,
                       bounded_linear_step=result.get('bounded_linear_step'))
        if not row['accepted']:
            status='stopped_rank_deficient' if result['status']=='unknown_native_local_rank' else 'stopped_no_decrease'
            reason='native_local_rank_deficient' if status=='stopped_rank_deficient' else 'backtracking_did_not_reduce_native_chi2'
            if result['status']=='unknown_bounded_linear_subproblem':
                status='stopped_bounded_linear_unresolved';reason='bounded_linear_subproblem_not_solved'
            row.update(parameters_after=point.tolist(),native_chi2_after=initial_chi2,
                       scaled_gradient_inf_after=gradient,stop_reason=reason)
            if use_bounds:row['projected_scaled_gradient_inf_after']=stopping_gradient
            history.append(row);on_iteration(history);break
        point=np.asarray(result['parameters'])
        row.update(parameters_after=point.tolist(),native_chi2_after=result['native_objective_chi2'],gradient_pending=True)
        on_iteration([*history,row])
        after,j_after=F.linearize(point,cells,observed,response)
        row.pop('gradient_pending',None)
        chi2=float(after@after);gradient_after,projected_after=gradient_info(point,j_after,after)
        stopping_after=projected_after['inf_norm'] if use_bounds else gradient_after
        delta=point-before;relative=(initial_chi2-chi2)/max(1.,initial_chi2);scaled_step=float(np.linalg.norm(delta/scales))
        row.update(parameters_after=point.tolist(),native_chi2_after=chi2,
            native_weighted_residual_rms=float(np.sqrt(np.mean(after**2))),relative_chi2_decrease=relative,
            parameter_step=delta.tolist(),scaled_step_l2=scaled_step,scaled_gradient_inf_after=gradient_after)
        if use_bounds:row['projected_scaled_gradient_inf_after']=stopping_after
        if stopping_after<=config['scaled_gradient_inf_tol']:
            status='numerical_converged';reason='projected_scaled_gradient_tolerance_met' if use_bounds else 'scaled_gradient_tolerance_met';row['stop_reason']=reason
        elif relative<=config['relative_chi2_tol'] and scaled_step<=config['scaled_step_tol']:
            status='numerical_converged';reason='relative_chi2_and_scaled_step_tolerances_met';row['stop_reason']=reason
        history.append(row);on_iteration(history)
        if status=='numerical_converged':break
    residual,jacobian=F.linearize(point,cells,observed,response)
    result={'parameters':point.tolist(),'optimization_status':status,'stop_reason':reason,'iterations':history,
        'attempted_steps':len(history),'accepted_steps':sum(row['accepted'] for row in history),
        'native_objective_chi2':float(residual@residual),'native_weighted_residual_rms':float(np.sqrt(np.mean(residual**2))),
        'final_scaled_gradient_inf':float(np.max(np.abs((jacobian*scales).T@residual))),
        'gradient_definition':'Infinity norm of (J diag(parameter_scales))^T r for objective chi2/2; residual r is tail-projected and whitened by the unchanged nominal sigma. Dimensionless scaled coordinates.',
        'parameter_scales':scales.tolist(),'parameter_scale_units':['mm','mm','mm','keV']*len(cells)+['ns']}
    if use_bounds:
        _,final_projected=gradient_info(point,jacobian,residual)
        result.update(step_solver='bounded_active_set',final_projected_scaled_gradient_inf=final_projected['inf_norm'],
            final_projected_gradient=final_projected,
            first_order_stationarity_tolerance_met=final_projected['inf_norm']<=config['scaled_gradient_inf_tol'],
            convergence_criterion=('configured_relative_decrease_and_step_stagnation_not_a_KKT_claim'
                if reason=='relative_chi2_and_scaled_step_tolerances_met' else reason))
    return result,residual,jacobian


def covariance(jacobian,scales):
    scaled=jacobian*scales;_,singular,right=np.linalg.svd(scaled,full_matrices=False)
    rank=int(np.linalg.matrix_rank(scaled));result={'rank':rank,'scaled_jacobian_singular_values':singular.tolist()}
    if rank<len(scales):return {**result,'matrix':None,'standard_deviation':None}
    inverse=(right.T/singular**2)@right
    matrix=inverse*scales[:,None]*scales[None,:];matrix=(matrix+matrix.T)/2
    return {**result,'matrix':matrix,'standard_deviation':np.sqrt(np.diag(matrix))}


def prepare(output,control_prefix,candidate_prefix,config):
    checked_config(config);output=Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
              (not output.exists() or not any(output.iterdir())),'Use an empty project-local local-fit root.')
    cases=[];bindings={};identity=None
    for name,path,oid in (('obs16',control_prefix,16),('trigger4',candidate_prefix,4)):
        path,old,_=F.checked(path);complete=W.read(path/'COMPLETE.json')
        W.require(complete['plan_sha256']==W.sha(path/'plan.json') and complete['observation_id']==oid and
                  all(W.sha(path/ref)==h for ref,h in complete['artifacts'].items()),'Retained prefix identity changed.')
        W.require(identity is None or identity==old['native_response_identity'],'Cases have different native detector responses.')
        identity=old['native_response_identity']
        initial_status=old.get('initial_candidate_status')
        if initial_status is None:
            fitted=F.read_gzip(W.ROOT/old['input_binding']['blind-fits-cubic.json.gz']['ref'])
            initial_status=next(row['status'] for row in fitted['fits'] if row['observation_id']==oid)
        case={'case_id':name,'observation_id':oid,'original_status':initial_status,'cells':old['cells'],
            'parameters':complete['parameters'],'bounds':old['bounds'],'parameter_order':old['parameter_order'],
            'source_prefix_ref':path.relative_to(W.ROOT).as_posix(),'source_prefix_sha256':W.sha(path/'COMPLETE.json'),
            'source_adc':old['input_binding']['adc-windows.npz'],'source_input_binding':old['input_binding'],
            'source_adc_window_volts_sha256':old.get('original_adc_window_volts_sha256'),
            'source_archive_adc_sha256':old.get('original_archive_adc_sha256'),
            'starting_direct_native_weighted_residual_rms':complete['native_weighted_residual_rms']}
        cases.append(case)
        for b in old['input_binding'].values():bindings[b['ref']]=b['sha256']
        for ref in ('plan.json','COMPLETE.json','native.sqlite','native-ready.json','forward-progress.json'):
            bindings[(path/ref).relative_to(W.ROOT).as_posix()]=W.sha(path/ref)
    output.mkdir(parents=True,exist_ok=True)
    request=F.native.mixed.native_request(output,1,response_mode='native_signals_only_v1',
        event_id_policy=F.native.mixed.STREAMING_EVENT_ID_POLICY,drift_cap_ns=1000.,corrected_native=True)
    refs=('gegi_native_local_fit.py','gegi_native_forward_refinement.py','gegi_blind_native.py',
          'gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py')
    plan={'kind':KIND,'cases':cases,'config':config,'native_response_identity':identity,'input_binding':bindings,
        'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},'native_request_sha256':W.sha(request),
        'main_position_difference_step_mm':.02,'sensitivity_case_id':'trigger4','sensitivity_position_difference_step_mm':.01,
        'noise_model':{'sigma_V':F.SIGMA_V,'pre_ADC_noise_rms_V':F.digital._PROFILE['optional_noise_rms_V'],
                      'ADC_lsb_V':F.digital._LSB_V,'p_min':1e-6,'free_decay_nuisance_parameters':34},
        'scope':'The original two ADC cases only; one worker, old response stores read-only, exact-node reuse and local queries. No truth, new transport, field solve or training grid.'}
    F.native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'cases':[row['case_id'] for row in cases],'config':config,'plan_sha256':W.sha(output/'plan.json'),'native_started':False}


def prepare_saved(output,source,center,config):
    """Expand every retained initial alternative, without using injected positions."""
    checked_config(config);output,source,center=map(lambda p:Path(p).resolve(),(output,source,center))
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
        (not output.exists() or not any(output.iterdir())),'Use a new project-local native validation root.')
    observations=F.read_gzip(source/'observations.json.gz');initial=F.read_gzip(source/'frozen-blind-fits.json.gz')
    adc_receipt=W.read(source/'adc-complete.json')
    for ref in ('observations.json.gz','adc-windows.npz'):
        W.require(W.sha(source/ref)==adc_receipt['artifacts'][ref]==initial['input_sha256'][ref],
                  'Saved validation ADC identity changed.')
    with np.load(center,allow_pickle=False) as archive:manifest=json.loads(archive['manifest_utf8'].tobytes())
    direct=W.ROOT/initial['direct_grid']['ref']
    W.require(W.sha(direct)==initial['direct_grid']['sha256'],'Frozen initial direct calibration changed.')
    with np.load(direct,allow_pickle=False) as archive:bank=json.loads(archive['manifest_utf8'].tobytes())
    center_sha=(bank['center_calibration']['archive_sha256'] if bank['kind']=='gegi_direct_position_calibration_v1'
                else bank['center_sha256'])
    W.require(center_sha==W.sha(center) and observations['native_response_identity']==manifest['native_response_identity']==bank['native_response_identity'],
              'Validation ADCs and calibration native identity differ.')
    geometry={row['id']:row for row in manifest['channels']};pitch=geometry[2]['strip_center_mm']-geometry[1]['strip_center_mm']
    observed={r['observation_id']:r for r in observations['observations']};rows=initial['fits'];ids=[r['observation_id'] for r in rows]
    W.require(len(ids)==len(set(ids))==adc_receipt['requested'] and set(ids)==set(observed),'Saved observation/mode census differs.')
    cases=[];initial_census=[]
    for row in rows:
        oid=row['observation_id'];obs=observed[oid]
        W.require(obs['status']=='measured' and row['alternatives'],'Every saved observation must retain its measured ADC and initial alternatives.')
        emax=max(50.,sum(r['slow_energy_keV'] for r in obs['measured_collectors'])*1.5)
        for index,alternative in enumerate(row['alternatives']):
            cells=alternative['cells'];n=len(cells)
            W.require(n in (1,2),'The frozen fit scope is single/two distinct cells.')
            point=[v for xyz,energy in zip(alternative['positions_mm'],alternative['energies_keV'],strict=True) for v in (*xyz,energy)]
            point.append(alternative['onset_relative_to_trigger_ns']);lo=[];hi=[]
            for cell in cells:
                x,y=(geometry[cid]['strip_center_mm'] for cid in cell)
                lo.extend((x-.4*pitch,y-.4*pitch,-5.,.01));hi.extend((x+.4*pitch,y+.4*pitch,5.,emax))
            lo.append(-40.);hi.append(20.)
            W.require(np.all(np.asarray(point)>lo) and np.all(np.asarray(point)<hi),'Preserve initial modes; an initial point is outside the frozen bounds.')
            case={'case_id':f'validation-{oid:02d}-mode-{index:02d}','observation_id':oid,'original_trigger_id':None,
                'original_status':row['status'],'initial_mode_index':index,'initial_alternative':alternative,
                'cells':cells,'parameters':point,'bounds':[lo,hi],
                'parameter_order':[f'{axis}{i+1}_{unit}' for i in range(n) for axis,unit in
                    (('x','mm'),('y','mm'),('z','mm'),('energy','keV'))]+['onset_ns'],
                'source_adc':{'ref':(source/'adc-windows.npz').relative_to(W.ROOT).as_posix(),'sha256':W.sha(source/'adc-windows.npz')},
                'source_input_binding':{},'source_adc_window_volts_sha256':None,'source_archive_adc_sha256':None,
                'mode_cluster_scales':[v for _ in cells for v in (.4*pitch,.4*pitch,5.,max(20.,emax/3.))]+[20.]}
            cases.append(case)
        initial_census.append({'observation_id':oid,'original_status':row['status'],'initial_mode_count':len(row['alternatives']),
            'missing_hypotheses':row.get('missing_hypotheses',[])})
    canonical=source/'direct-native-fits.json.gz';seal=source/'direct-native-fits-COMPLETE.json'
    W.require(not canonical.exists() and not seal.exists(),'Preserve any previously sealed canonical native validation.')
    bindings={}
    for path in (source/'observations.json.gz',source/'adc-windows.npz',source/'adc-complete.json',source/'frozen-blind-fits.json.gz',center,direct):
        bindings[path.relative_to(W.ROOT).as_posix()]=W.sha(path)
    for case in cases:case['source_input_binding']={Path(ref).name:{'ref':ref,'sha256':h} for ref,h in bindings.items()}
    output.mkdir(parents=True,exist_ok=True)
    request=F.native.mixed.native_request(output,1,response_mode='native_signals_only_v1',
        event_id_policy=F.native.mixed.STREAMING_EVENT_ID_POLICY,drift_cap_ns=1000.,corrected_native=True)
    refs=('gegi_native_local_fit.py','gegi_native_forward_refinement.py','gegi_blind_native.py',
          'gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py')
    plan={'kind':KIND,'cases':cases,'config':config,'native_response_identity':manifest['native_response_identity'],
        'input_binding':bindings,'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},
        'native_request_sha256':W.sha(request),'main_position_difference_step_mm':.02,'sensitivity_case_id':None,
        'reuse_prefix_sources':[],'source_observation_count':len(rows),'source_initial_mode_count':len(cases),
        'initial_mode_census':initial_census,'manifest_source':source.relative_to(W.ROOT).as_posix(),
        'canonical_fits_ref':canonical.relative_to(W.ROOT).as_posix(),'canonical_seal_ref':seal.relative_to(W.ROOT).as_posix(),
        'noise_model':{'sigma_V':F.SIGMA_V,'pre_ADC_noise_rms_V':F.digital._PROFILE['optional_noise_rms_V'],
                      'ADC_lsb_V':F.digital._LSB_V,'p_min':1e-6,'free_decay_nuisance_parameters':34},
        'scope':'Every original ADC and initial mode; no compatible-status filter, truth, injected-position native store, new transport or training grid. Only local native forward queries.'}
    F.native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'observations':len(rows),'initial_modes':len(cases),'site_modes':sum(len(c['cells']) for c in cases),
        'config':config,'plan_sha256':W.sha(output/'plan.json'),'native_started':False}


def _checked_reuse_prefix_sources(sources, manifest):
    """Bind sealed old point responses without admitting old solver/fit weights."""
    sources = [] if sources is None else sources
    names = ('plan.json','native-request.json','native-ready.json','native.sqlite',
             'forward-progress.json','RUN_COMPLETE.json')
    W.require(type(sources) is list and len({row['source_prefix_ref'] for row in sources})==len(sources),
        'Declare each read-only saved native prefix exactly once.')
    bindings = {}
    for source in sources:
        W.require(set(source)=={'source_prefix_ref','bindings','native_response_identity'} and
            set(source['bindings'])==set(names), 'Bind every original native request/ready/store/progress/run and physical identity.')
        prefix=W.safe_path(W.ROOT,source['source_prefix_ref']); paths={}
        for name,item in source['bindings'].items():
            W.require(set(item)=={'ref','sha256'} and item['ref']==source['source_prefix_ref']+'/'+name,
                'Each reused native file must retain its exact original prefix/name.')
            path=W.safe_path(W.ROOT,item['ref'])
            W.require(W.sha(path)==item['sha256'],'An original reused native input changed: '+item['ref'])
            W.require(item['ref'] not in bindings or bindings[item['ref']]==item['sha256'],
                'A reused native path has conflicting hashes.')
            paths[name]=path;bindings[item['ref']]=item['sha256']
        old,request,ready,progress,complete=(W.read(paths[name]) for name in
            ('plan.json','native-request.json','native-ready.json','forward-progress.json','RUN_COMPLETE.json'))
        actual=F.admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        W.require(source['native_response_identity']==old['native_response_identity']==actual==manifest['native_response_identity'] and
            ready['channels']==manifest['channels'] and ready['request_sha256']==source['bindings']['native-request.json']['sha256'] and
            old['native_request_sha256']==ready['request_sha256'] and
            ready['field_cache_sha256']==actual['field_cache_sha256'] and
            ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
            ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'],
            'Reused point responses must have the exact original detector/fields/native arithmetic/channels identity.')
        W.require(complete['plan_sha256']==source['bindings']['plan.json']['sha256'] and
            all(complete['artifacts'][name]==source['bindings'][name]['sha256'] for name in
                ('native-ready.json','native.sqlite','forward-progress.json')) and
            complete['unavailable_native_points']==0 and
            len(progress['groups'])==complete['new_native_groups'] and all(row['qualified'] for row in progress['groups']),
            'Reuse the whole sealed qualified point cache; unknown/failed native nodes cannot be silently dropped or replaced by zero.')
        store=F.native.open_store(prefix)
        try:
            sealed=store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
            identity=store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
            keys=list(store.keys()); expected=[(i,0) for i in range(len(progress['groups']))]
            W.require(sealed is not None and identity is not None and keys==expected,
                'A reused native store must be sealed with the complete original event/group census.')
            seal=json.loads(sealed[0]);stored_identity=json.loads(identity[0])
            W.require(seal['plan_sha256']==stored_identity['identity']['plan_sha256']==source['bindings']['plan.json']['sha256'] and
                seal['new_group_keys']==[list(key) for key in expected],
                'The sealed reused point store belongs to another original plan or group ledger.')
        finally:store.close()
    return sources,bindings


def prepare_candidate(output,run,initial_fit,center,direct_grid,config=None,*,reuse_prefix_sources=None):
    """Bind every retained blind mode to one original candidate's signed ADC."""
    import gegi_candidate_blind_fit as candidate
    import gegi_direct_position_calibration as calibration

    output,run,initial_fit,center,direct_grid=map(lambda p:Path(p).resolve(),
        (output,run,initial_fit,center,direct_grid))
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
        (not output.exists() or not any(output.iterdir())),'Use an empty project-local native-fit directory.')
    initial=F.read_gzip(initial_fit);tid=initial['observation']['original_trigger_id']
    files={'acquisition':run/'candidate-acquisition.json','candidate_archive':run/candidate.storage.ARCHIVE_NAME,
        'center_calibration':center,'direct_grid':direct_grid}
    W.require(initial['kind']==candidate.KIND and initial['input_sha256']=={k:W.sha(p) for k,p in files.items()},
        'The original candidate, acquisition or calibration differs from its blind fit.')
    import gegi_center_native_seed as center_seed
    center_initialization=initial.get('initialization',{}).get('kind')==center_seed.KIND
    default_config=CENTER_INITIALIZATION_CONFIG if center_initialization else DEFAULT_CONFIG
    config=checked_config(dict(default_config if config is None else config))
    if center_initialization:
        config.setdefault('step_solver','bounded_active_set')
    else:
        W.require(config.get('step_solver','unconstrained')=='unconstrained',
                  'The bounded step belongs only to the explicitly declared center-initialization route.')
    if center_initialization:
        import gegi_joint_calibration as centers
        manifest,_,content_sha,archive_sha=centers.load(center)
        with np.load(direct_grid,allow_pickle=False) as archive:
            bank=json.loads(archive['manifest_utf8'].tobytes())
        W.require(initial['initialization'].get('direct_grid_used') is False and
            initial['fit'].get('kind')==center_seed.KIND and
            initial['fit'].get('status')=='native_initialization_only' and
            initial['initialization_source_sha256']==W.sha(center_seed.__file__) and
            bank.get('kind')==calibration.KIND and bank['identity']==manifest['identity'] and
            bank['center_calibration']=={'content_sha256':content_sha,'archive_sha256':archive_sha},
            'Keep the explicit center-only initializer and the unchanged declared calibration bindings.')
    else:
        manifest,_,bank=calibration.load(center,direct_grid)
    observed,volts,provenance=candidate.observation(run,tid,manifest)
    W.require(observed['status']=='measured' and F.storage.encoded(observed)==F.storage.encoded(initial['observation']) and
        F.storage.encoded(provenance)==F.storage.encoded(initial['provenance']) and initial['fit']['alternatives'],
        'Native refinement needs the exact measured ADC and retained initial alternatives.')
    W.require(bank['native_response_identity']==manifest['native_response_identity']==initial['direct_grid']['native_response_identity'],
        'Direct, center and observed native-response identities differ.')
    reuse_prefix_sources,reuse_bindings=_checked_reuse_prefix_sources(reuse_prefix_sources,manifest)
    volts=np.asarray(volts);codes=np.rint(volts/F.digital._LSB_V).astype('<i4')
    W.require(volts.shape==(34,len(F.SAMPLE_NS)) and np.isfinite(volts).all() and
        np.array_equal(volts,codes*F.digital._LSB_V) and np.all(codes>=F.digital._ADC_MIN) and np.all(codes<=F.digital._ADC_MAX) and
        F.storage.sha(np.asarray(volts,dtype='<f8',order='C'))==observed['adc_window_volts_sha256'],
        'Keep all 34 original signed ADC channels without interpolation or resampling.')
    geometry={row['id']:row for row in manifest['channels']};pitch=geometry[2]['strip_center_mm']-geometry[1]['strip_center_mm']
    emax=max(50.,sum(row['slow_energy_keV'] for row in observed['measured_collectors'])*1.5)
    cases=[]
    for index,alternative in enumerate(initial['fit']['alternatives']):
        cells=alternative['cells'];n=len(cells)
        W.require(n in (1,2) and len(alternative['positions_mm'])==len(alternative['energies_keV'])==n,
            'The native fitter supports one or two retained interaction sites.')
        point=[v for xyz,energy in zip(alternative['positions_mm'],alternative['energies_keV'],strict=True) for v in (*xyz,energy)]
        point.append(alternative['onset_relative_to_trigger_ns']);lo=[];hi=[]
        for cell in cells:
            x,y=(geometry[cid]['strip_center_mm'] for cid in cell)
            lo.extend((x-.4*pitch,y-.4*pitch,-5.,.01));hi.extend((x+.4*pitch,y+.4*pitch,5.,emax))
        lo.append(-40.);hi.append(20.)
        W.require(np.all(np.asarray(point)>lo) and np.all(np.asarray(point)<hi),
            'A retained blind mode is outside the native fit bounds; preserve the initial result.')
        cases.append({'case_id':f'trigger-{tid}-mode-{index}','observation_id':tid,'original_trigger_id':tid,
            'original_status':initial['status'],'initial_mode_index':index,'initial_alternative':alternative,
            'cells':cells,'parameters':point,'bounds':[lo,hi],
            'parameter_order':[f'{axis}{i+1}_{unit}' for i in range(n) for axis,unit in
                (('x','mm'),('y','mm'),('z','mm'),('energy','keV'))]+['onset_ns'],
            'source_adc_window_volts_sha256':observed['adc_window_volts_sha256'],
            'source_archive_adc_sha256':observed['archive_adc_sha256'],
            'mode_cluster_scales':[v for _ in cells for v in (.4*pitch,.4*pitch,5.,max(20.,emax/3.))]+[20.]})
    output.mkdir(parents=True,exist_ok=True)
    with (output/'adc-windows.npz').open('xb') as stream:np.savez_compressed(stream,**{str(tid):codes})
    W.write(output/'candidate-observation.json',observed)
    original_request,_=candidate.imaging._request_chain(run,W.read(run/'candidate-acquisition.json'))
    numerics=original_request.get('numerics',{})
    request=F.native.mixed.native_request(output,1,response_mode='native_signals_only_v1',
        event_id_policy=F.native.mixed.STREAMING_EVENT_ID_POLICY,
        drift_cap_ns=numerics.get('drift_cap_ns',1000.),corrected_native=numerics.get('analytic_semiconductor_boundary',False))
    W.require(F.admission.native_response_identity(W.read(request),field_precision_bits=manifest['native_response_identity']['field_precision_bits'])
        ==manifest['native_response_identity'],'The current native worker cannot reproduce the selected calibration identity.')
    files.update(initial_candidate_fit=initial_fit,**{'adc-windows.npz':output/'adc-windows.npz',
        'candidate_observation':output/'candidate-observation.json'})
    bindings={k:{'ref':p.relative_to(W.ROOT).as_posix(),'sha256':W.sha(p)} for k,p in files.items()}
    W.require(all(item['ref'] not in reuse_bindings or reuse_bindings[item['ref']]==item['sha256'] for item in bindings.values()),
        'A reused native source conflicts with the current observed input binding.')
    for case in cases:case.update(source_adc=bindings['adc-windows.npz'],source_input_binding=bindings)
    refs=('gegi_native_local_fit.py','gegi_native_forward_refinement.py','gegi_blind_native.py',
        'gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py',
        'gegi_candidate_blind_fit.py','gegi_direct_position_calibration.py')
    if center_initialization:
        refs+=('gegi_center_native_seed.py','gegi_joint_calibration.py','gegi_bounded_gauss_newton.py')
    plan={'kind':KIND,'candidate_source':True,'original_trigger_id':tid,'cases':cases,'config':config,
        'native_response_identity':manifest['native_response_identity'],
        'input_binding':{**{b['ref']:b['sha256'] for b in bindings.values()},**reuse_bindings},
        'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},'native_request_sha256':W.sha(request),
        'main_position_difference_step_mm':.02,'sensitivity_case_id':None,'reuse_prefix_sources':reuse_prefix_sources,
        'initial_fit_state':{k:v for k,v in initial['fit'].items() if k!='alternatives'},
        'source_initial_mode_count':len(cases),
        'noise_model':{'sigma_V':F.SIGMA_V,'pre_ADC_noise_rms_V':F.digital._PROFILE['optional_noise_rms_V'],
            'ADC_lsb_V':F.digital._LSB_V,'p_min':1e-6,'free_decay_nuisance_parameters':34},
        'scope':'One original candidate and every retained blind mode; all34 measured ADC, no truth, new transport or field solve.'}
    if center_initialization:
        plan['initialization']=dict(initial['initialization'],
            center_config=initial['fit']['config'],
            native_query_bound_per_mode='site_count * (7 + 10 * configured_max_steps)',
            native_query_bound=sum(len(case['cells'])*(7+10*config['max_steps']) for case in cases),
            scope='Center XY is an initial value only. Every retained basin enters the bounded-step free-XYZ exact-native solver; physical response, bounds and stopping tolerances are unchanged.')
    F.native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'original_trigger_id':tid,'initial_modes':len(cases),'plan_sha256':W.sha(output/'plan.json'),'native_started':False}


def checked(output):
    output=Path(output).resolve();plan=W.read(output/'plan.json');request=W.read(output/'native-request.json')
    W.require(plan['kind']==KIND and W.sha(output/'native-request.json')==plan['native_request_sha256'] and
        all(W.sha(W.ROOT/ref)==h for ref,h in plan['input_binding'].items()) and
        all(W.sha(Path(__file__).with_name(ref))==h for ref,h in plan['source_sha256'].items()),'Local-fit inputs, old stores or implementation changed.')
    return output,plan,request


class ReuseResponses:
    """Old nodes never enter NativeResponse.cache: fresh IDs therefore start at 0."""
    def __init__(self,cases,fresh):
        self.fresh=fresh;self.old={};self.hits=Counter();self.active_case=None;self.new_assignments=[];self.source_census=[]
        for case in cases:
            path=W.ROOT/case['source_prefix_ref'];rows=W.read(path/'forward-progress.json')['groups']
            ready=W.read(path/'native-ready.json');store=F.native.open_store(path)
            try:
                keys=list(store.keys());W.require(keys==[(i,0) for i in range(len(rows))],'Old response group census changed.')
                for row in rows:
                    eid=row['event_id'];cell=tuple(row['cell']);xyz=tuple(row['position_mm']);key=(cell,xyz)
                    saved,signals=store.read(eid,0,with_signals=True)
                    step=saved['input_group']['steps'][0]
                    W.require(row['qualified'] and F.native.center.qualify_cell(saved,signals,cell) and
                        step['position_mm']==list(xyz) and step['energy_keV']==F.native.ENERGY_KEV and key not in self.old,
                        'Old point response identity, intended cell or uniqueness changed.')
                    self.old[key]={'pulse':F.pulse.prepare_native(signals,ready['channels'],terminal_complete=True),
                        'source_ref':case['source_prefix_ref'],'source_event_id':eid,'cell':list(cell),'position_mm':list(xyz)}
                self.source_census.append({'source_ref':case['source_prefix_ref'],'old_group_keys':keys})
            finally:store.close()

    def __call__(self,position,cell,onset):
        key=(tuple(cell),tuple(float(v) for v in position))
        if key in self.old:
            self.hits[(self.active_case,key)]+=1;time_ns=F.SAMPLE_NS-float(onset);voltage=np.zeros((34,len(time_ns)))
            active=time_ns>=0;voltage[:,active]=F.pulse._sample_pulse(self.old[key]['pulse'],time_ns[active])/F.native.ENERGY_KEV
            return voltage
        before=len(self.fresh.records)
        try:return self.fresh(position,cell,onset)
        finally:
            if len(self.fresh.records)>before:self.new_assignments.append({'case_id':self.active_case,'new_event_id':self.fresh.records[-1]['event_id']})

    def receipt(self):
        return {'old_sources':self.source_census,'old_unique_nodes_loaded':len(self.old),
            'reused_old_unique_nodes':len({key for _,key in self.hits}),
            'old_hits':[{'case_id':name,'calls':count,**{k:v for k,v in self.old[key].items() if k!='pulse'}} for (name,key),count in self.hits.items()],
            'new_assignments':self.new_assignments,'new_group_count':len(self.fresh.records)}


def run(output):
    output,plan,request=checked(output)
    if (output/'RUN_COMPLETE.json').exists():
        result=W.read(output/'RUN_COMPLETE.json')
        W.require(all(W.sha(output/ref)==h for ref,h in result['artifacts'].items()),'Completed local-fit native outputs changed.')
        return result
    begun=time.perf_counter();monitor=F.Monitor(output);monitor.data['available_memory_before_worker_bytes']=F.available_memory()
    worker=F.native.response.ResidentWorker(output/'native-request.json',output/'native-spool');store=None;states=[]
    try:
        with monitor:
            start=time.perf_counter();ready=worker.start();load_seconds=time.perf_counter()-start
            monitor.pids['native']=worker.process.pid;monitor.sample()
            actual=F.admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
            W.require(actual==plan['native_response_identity'] and ready['new_field_solve'] is False and
                ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
                ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
                all(ready['source_code_sha256'].get(k)==v for k,v in actual['source_sha256'].items()),'Local-fit worker native identity differs from original ADCs.')
            W.write(output/'native-ready.json',ready);path=output/'native.sqlite'
            store=F.storage.Store(path,{'plan_sha256':W.sha(output/'plan.json')},create=not path.exists())
            fresh=F.NativeResponse(worker,store,ready['channels'],output,monitor)
            response=ReuseResponses(plan.get('reuse_prefix_sources',plan['cases']),fresh)
            arrays={}
            for case in plan['cases']:
                name=case['case_id'];response.active_case=name;start_id=len(fresh.records)
                with np.load(W.ROOT/case['source_adc']['ref'],allow_pickle=False) as windows:
                    observed=windows[str(case['observation_id'])]*F.digital._LSB_V
                active_history=[]
                def checkpoint(history):
                    active_history[:]=history
                    W.write(output/'iterations.json',{'completed_cases':states,'active_case_id':name,'active_iterations':history})
                try:
                    result,residual,jacobian=solve_case(case['parameters'],case['cells'],observed,response,case['bounds'],plan['config'],checkpoint)
                except F.NativePointUnavailable as error:
                    last=active_history[-1]['parameters_after'] if active_history else case['parameters']
                    result={'parameters':last,'optimization_status':'stopped_native_unavailable',
                        'stop_reason':'known_native_point_unavailable','iterations':list(active_history),
                        'attempted_steps':len(active_history),'accepted_steps':sum(r['accepted'] for r in active_history),
                        'native_objective_chi2':None,'native_weighted_residual_rms':None,'final_scaled_gradient_inf':None,
                        'native_failure':error.record,'failed_prefix_context':getattr(error,'prefix_context',None)}
                    residual=jacobian=None
                result.update(case_id=name,observation_id=case['observation_id'],original_status=case['original_status'],
                    original_trigger_id=case.get('original_trigger_id',case['observation_id'] if name=='trigger4' else None),
                    source_adc_identity={'file_binding':case['source_adc'],'voltage_window_sha256':F.storage.sha(np.asarray(observed,dtype='<f8',order='C')),
                                         'archive_adc_sha256':case['source_archive_adc_sha256'],'input_binding':case['source_input_binding']},
                    cells=case['cells'],parameter_order=case['parameter_order'],new_evaluation_ids=[start_id,len(fresh.records)])
                for key in ('initial_mode_index','initial_alternative','mode_cluster_scales'):
                    if key in case:result[key]=case[key]
                states.append(result)
                if residual is not None:
                    arrays[name+'_residual']=residual;arrays[name+'_jacobian']=jacobian
                    arrays[name+'_prediction_V']=F.predict(result['parameters'],case['cells'],response)
                if residual is not None and name==plan['sensitivity_case_id']:
                    before=len(fresh.records);half_r,half_j=F.linearize(result['parameters'],case['cells'],observed,response,position_step_mm=.01)
                    W.require(np.array_equal(half_r,residual),'Sensitivity check changed the final model response or ADC residual.')
                    arrays[name+'_jacobian_half']=half_j;result['sensitivity_new_evaluation_ids']=[before,len(fresh.records)]
                W.write(output/'iterations.json',{'completed_cases':states,'active_case_id':None,'active_iterations':[]})
            expected=[(i,0) for i in range(len(fresh.records))]
            W.require(list(store.keys())==expected and [r['event_id'] for r in fresh.records]==list(range(len(fresh.records))) and
                [r['new_event_id'] for r in response.new_assignments]==list(range(len(fresh.records))), 'New native group/mapping census changed.')
            W.write(output/'reuse-census.json',response.receipt())
            with (output/'final-direct-arrays.npz').open('xb') as stream:np.savez_compressed(stream,**arrays)
            if store.db.execute('SELECT 1 FROM completion').fetchone() is None:store.seal({'plan_sha256':W.sha(output/'plan.json'),'new_group_keys':expected})
            store.close();store=None
        result={'kind':KIND,'status':'native_steps_completed_response_check_pending','plan_sha256':W.sha(output/'plan.json'),
            'cases':states,'new_native_groups':len(fresh.records),'newly_executed_native_groups':fresh.new_groups,
            'unavailable_native_points':len(fresh.unavailable),
            'worker_load_seconds':load_seconds,'elapsed_seconds':time.perf_counter()-begun,
            'artifacts':{ref:W.sha(output/ref) for ref in ('native.sqlite','native-ready.json','forward-progress.json','iterations.json','reuse-census.json','final-direct-arrays.npz')}}
        F.native.mixed.candidates.write_new(output/'RUN_COMPLETE.json',result);return result
    except BaseException as error:
        with (output/'failures.jsonl').open('a',encoding='utf-8') as stream:stream.write(json.dumps({'error':str(error),'type':type(error).__name__})+'\n')
        raise
    finally:
        if store is not None:store.close()
        worker.close();W.write(output/'resources.json',monitor.data)


def finalize(output):
    from scipy.stats import chi2
    output,plan,_=checked(output);run_result=W.read(output/'RUN_COMPLETE.json')
    W.require(run_result['plan_sha256']==W.sha(output/'plan.json') and
              all(W.sha(output/ref)==h for ref,h in run_result['artifacts'].items()),'Final direct response or native artifacts changed.')
    if (output/'COMPLETE.json').exists():
        prior=W.read(output/'COMPLETE.json')
        path=W.ROOT/prior['fits_ref'] if 'fits_ref' in prior else output/'native-local-fits.json.gz'
        W.require(W.sha(path)==prior['fits_sha256'],'Final local-fit receipt changed.');return prior
    fits=[];sensitivity=None
    with np.load(output/'final-direct-arrays.npz',allow_pickle=False) as arrays:
        for case,result in zip(plan['cases'],run_result['cases'],strict=True):
            name=case['case_id'];W.require(name==result['case_id'],'Case identity changed.')
            if result['optimization_status']=='stopped_native_unavailable':
                fits.append({**result,'kind':KIND,'status':'unknown_native_response','current_response_status':'unavailable_native',
                    'point_estimate_status':'unavailable_direct_response','alternatives':[],
                    'uncertainty_calibration_status':'unavailable_native_response'})
                continue
            point=np.asarray(result['parameters']);n=len(case['cells']);residual=arrays[name+'_residual'];jac=arrays[name+'_jacobian']
            scales=scales_for(case['cells']);cov=covariance(jac,scales);dof=len(residual)-34-len(point)
            p=float(chi2.sf(float(residual@residual),dof));compatible=p>=plan['noise_model']['p_min']
            lo,hi=map(np.asarray,case['bounds']);boundaries=[label for label,v,a,b in zip(case['parameter_order'],point,lo,hi,strict=True) if min(v-a,b-v)<1e-4]
            indices=[4*i+j for i in range(n) for j in range(3)];matrix=cov['matrix']
            local_status='rank_deficient' if matrix is None else 'boundary_conditional' if boundaries else 'local_linearized'
            site=point[:-1].reshape(n,4)
            alternative={'cells':case['cells'],'positions_mm':site[:,:3].tolist(),'energies_keV':site[:,3].tolist(),
                'onset_relative_to_trigger_ns':float(point[-1]),'parameters':point.tolist(),'parameter_names':case['parameter_order'],
                'physical_parameter_names':case['parameter_order'],'joint_covariance':None if matrix is None else matrix.tolist(),
                'position_covariance_mm2':None if matrix is None else matrix[np.ix_(indices,indices)].tolist(),
                'local_covariance_status':local_status,'covariance_scope':'Conditional local noise sensitivity from the final direct-native Jacobian, not the old interpolation Jacobian. Finite-difference sensitivity and physics/model error are not calibrated by independent coverage. No global uniqueness claim.',
                'model_compatible':compatible,'nominal_noise_p_value':p,'objective_chi2':float(residual@residual),'dof':dof,
                'weighted_residual_rms':float(np.sqrt(np.mean(residual**2))),'weight':1.,'boundaries':boundaries,
                'optimizer_success':result['optimization_status']=='numerical_converged','optimization_status':result['optimization_status'],
                'scaled_jacobian_singular_values':cov['scaled_jacobian_singular_values']}
            row={**result,'kind':KIND,'status':'fitted' if compatible and matrix is not None else 'unknown_model_incompatible' if not compatible else 'ambiguous',
                'current_response_status':'nominal_noise_consistent' if compatible else 'nominal_noise_inconsistent',
                'point_estimate_status':'available_local_estimate' if compatible else 'model_limited_local_estimate',
                'uncertainty_calibration_status':'not_independently_validated_for_direct_native_estimator',
                'alternatives':[alternative],'mode_scope':'One retained initial local basin; no global uniqueness or alternate-topology search.'}
            if (plan.get('initialization',{}).get('kind')=='gegi_measured_center_native_seed_v1' and
                    result['optimization_status']!='numerical_converged'):
                row.update(status='unknown_numerically_unresolved',
                    point_estimate_status='unconverged_local_diagnostic',
                    numerical_convergence_required=True)
            fits.append(row)
            if name==plan['sensitivity_case_id']:
                half=arrays[name+'_jacobian_half'];half_cov=covariance(half,scales)
                sensitivity={'case_id':name,'position_steps_mm':[.02,.01],
                    'same_final_parameters':point.tolist(),'same_residual_objective_chi2':float(residual@residual),
                    'new_native_evaluation_ids':result['sensitivity_new_evaluation_ids'],
                    'scaled_jacobian_relative_frobenius_change':float(np.linalg.norm((half-jac)*scales)/np.linalg.norm(jac*scales)),
                    'scaled_gradient_inf_main':float(np.max(np.abs((jac*scales).T@residual))),
                    'scaled_gradient_inf_half':float(np.max(np.abs((half*scales).T@residual))),
                    'rank_main':cov['rank'],'rank_half':half_cov['rank'],
                    'standard_deviation_main':None if matrix is None else cov['standard_deviation'].tolist(),
                    'standard_deviation_half':None if half_cov['matrix'] is None else half_cov['standard_deviation'].tolist(),
                    'standard_deviation_relative_change':None if matrix is None or half_cov['matrix'] is None else (half_cov['standard_deviation']/cov['standard_deviation']-1).tolist(),
                    'parameter_order':case['parameter_order'],'scope':'One final trigger4 point only; derivative/covariance sensitivity, not a second optimization or a convergence pass gate.'}
    if plan.get('manifest_source'):
        return seal_saved_modes(output,plan,run_result,fits,chi2)
    if plan.get('candidate_source'):
        return seal_candidate_modes(output,plan,run_result,fits,chi2)
    result={'kind':KIND,'fits':fits,'config':plan['config'],'sensitivity':sensitivity,
        'plan_sha256':W.sha(output/'plan.json'),'native_run_sha256':W.sha(output/'RUN_COMPLETE.json'),
        'scope':'Original status, numerical stopping, final response consistency and conditional covariance are distinct. Fitted denotes a retained response-consistent local estimate, not global uniqueness or calibrated confidence.'}
    with gzip.open(output/'native-local-fits.json.gz','xt',encoding='utf-8') as stream:json.dump(result,stream,allow_nan=False,separators=(',',':'))
    receipt={'kind':KIND,'status':'completed_two_original_ADC_cases','config':plan['config'],
        'cases':[{'case_id':r['case_id'],'original_status':r['original_status'],'status':r['status'],
            'current_response_status':r['current_response_status'],'optimization_status':r['optimization_status'],'stop_reason':r['stop_reason'],
            'native_weighted_residual_rms':r['native_weighted_residual_rms'],'attempted_steps':r['attempted_steps'],
            'accepted_steps':r['accepted_steps'],'final_scaled_gradient_inf':r['final_scaled_gradient_inf'],
            'nominal_noise_p_value':r['alternatives'][0]['nominal_noise_p_value'] if r['alternatives'] else None} for r in fits],
        'sensitivity':sensitivity,'new_native_groups':run_result['new_native_groups'],'worker_load_seconds':run_result['worker_load_seconds'],
        'native_run_elapsed_seconds':run_result['elapsed_seconds'],'fits_sha256':W.sha(output/'native-local-fits.json.gz'),
        'native_run_sha256':W.sha(output/'RUN_COMPLETE.json'),'plan_sha256':W.sha(output/'plan.json')}
    F.native.mixed.candidates.write_new(output/'COMPLETE.json',receipt);return receipt


def merge_observation_modes(modes,cutoff):
    """Exactly the initial fitter's same-cell/order, normalized <1e-3 rule."""
    evaluated=[row for row in modes if row['alternatives']];unavailable=[row['initial_mode_index'] for row in modes if not row['alternatives']]
    first=modes[0]
    base={'observation_id':first['observation_id'],'original_trigger_id':first.get('original_trigger_id'),'original_status':first['original_status'],
        'source_adc_identity':first['source_adc_identity'],'initial_alternatives':[r['initial_alternative'] for r in modes],
        'initial_mode_count':len(modes),'unavailable_initial_mode_indices':unavailable,
        'mode_coverage_status':'incomplete_native_support' if unavailable else 'all_initial_modes_evaluated',
        'mode_outcomes':[{'initial_mode_index':r['initial_mode_index'],'status':r['status'],
            'optimization_status':r['optimization_status'],'stop_reason':r['stop_reason'],
            'objective_chi2':r['alternatives'][0]['objective_chi2'] if r['alternatives'] else None,
            'completion_sha256':F.storage.sha(F.storage.encoded(r))} for r in modes]}
    if not evaluated:
        return {**base,'status':'unknown_native_response','current_response_status':'unavailable_native',
            'point_estimate_status':'unavailable_direct_response','optimization_status':'all_modes_native_unavailable',
            'alternatives':[],'mode_clusters':[]}
    evaluated=sorted(evaluated,key=lambda row:row['alternatives'][0]['objective_chi2']);clusters=[]
    for row in evaluated:
        alt=row['alternatives'][0];point=np.asarray(alt['parameters']);scales=np.asarray(row['mode_cluster_scales'])
        duplicate=next((group for group in clusters if group['representative']['cells']==alt['cells'] and
            np.linalg.norm((point-np.asarray(group['representative']['parameters']))/scales)<1e-3),None)
        if duplicate is None:clusters.append({'representative':alt,'representative_row':row,'initial_mode_indices':[row['initial_mode_index']]})
        else:duplicate['initial_mode_indices'].append(row['initial_mode_index'])
    best=clusters[0]['representative'];selected=[c for c in clusters if c['representative']['objective_chi2']-best['objective_chi2']<=cutoff]
    weights=np.exp(-.5*np.asarray([c['representative']['objective_chi2']-best['objective_chi2'] for c in selected]));weights/=weights.sum()
    alternatives=[]
    for group,weight in zip(selected,weights,strict=True):
        alternatives.append({**group['representative'],'weight':float(weight),'merged_initial_mode_indices':group['initial_mode_indices']})
    compatible=best['model_compatible'];status=('unknown_incomplete_support' if unavailable else
        'unknown_model_incompatible' if not compatible else 'ambiguous' if len(selected)>1 or best['joint_covariance'] is None else 'fitted')
    return {**base,'status':status,'current_response_status':'nominal_noise_consistent' if compatible else 'nominal_noise_inconsistent',
        'point_estimate_status':'available_local_estimate' if compatible else 'model_limited_local_estimate',
        'parameters':best['parameters'],'optimization_status':clusters[0]['representative_row']['optimization_status'],
        'stop_reason':clusters[0]['representative_row']['stop_reason'],'alternatives':alternatives,
        'mode_clusters':[{'representative_initial_mode_index':c['representative_row']['initial_mode_index'],
            'initial_mode_indices':c['initial_mode_indices'],'objective_chi2':c['representative']['objective_chi2'],
            'retained':c in selected} for c in clusters],
        'mode_weight_scope':'Relative native waveform likelihood conditional on evaluated retained modes; unavailable native support remains unknown and is not assigned zero mass.',
        'uncertainty_calibration_status':'conditional_final_direct_jacobian_pending_saved_truth_scoring',
        'mode_scope':'Only the complete initial mode list was refined; global uniqueness and alternative topologies outside that list were not tested.'}


def _write_new_gzip(path,value):
    if path.exists():
        W.require(F.storage.encoded(F.read_gzip(path))==F.storage.encoded(value),'Existing finalization output differs; preserve it.')
        return
    with gzip.open(path,'xt',encoding='utf-8') as stream:json.dump(value,stream,allow_nan=False,separators=(',',':'))


def seal_candidate_modes(output,plan,run_result,modes,chi2):
    """Seal a candidate without dropping unsupported initial modes/topologies."""
    expected=[(c['observation_id'],c['initial_mode_index']) for c in plan['cases']]
    actual=[(r['observation_id'],r['initial_mode_index']) for r in modes]
    W.require(actual==expected and len(actual)==len(set(actual))==plan['source_initial_mode_count'] and
        all(r['original_trigger_id']==plan['original_trigger_id'] for r in modes),
        'Every original candidate mode must have one retained native outcome.')
    fit=merge_observation_modes(modes,float(chi2.ppf(.95,len(modes[0]['parameters']))))
    fit['uncertainty_calibration_status']='not_independently_validated_for_direct_native_estimator'
    fit['initial_fit_state']=plan['initial_fit_state']
    if plan.get('initialization',{}).get('kind')=='gegi_measured_center_native_seed_v1':
        unresolved=[row['initial_mode_index'] for row in modes if row['alternatives'] and
                    row['optimization_status']!='numerical_converged']
        fit.update(numerical_convergence_required=True,unconverged_initial_mode_indices=unresolved)
        if unresolved and not fit['unavailable_initial_mode_indices']:
            fit.update(status='unknown_numerically_unresolved',
                point_estimate_status='unconverged_local_diagnostic')
    if plan['initial_fit_state'].get('missing_hypotheses'):
        fit['status']='unknown_incomplete_topology_support'
        fit['missing_hypotheses']=plan['initial_fit_state']['missing_hypotheses']
    payload={'kind':KIND,'fits':[fit],'mode_fits':modes,'config':plan['config'],
        'plan_sha256':W.sha(output/'plan.json'),'native_run_sha256':W.sha(output/'RUN_COMPLETE.json'),
        'scope':'Original candidate, complete retained mode outcomes and conditional local covariance; no calibrated confidence or global uniqueness.'}
    _write_new_gzip(output/'native-local-fits.json.gz',payload)
    receipt={'kind':KIND,'status':'all_candidate_initial_modes_processed','original_trigger_id':plan['original_trigger_id'],
        'initial_modes':len(modes),'unavailable_mode_count':sum(not r['alternatives'] for r in modes),
        'fit_status':fit['status'],'fits_sha256':W.sha(output/'native-local-fits.json.gz'),
        'plan_sha256':payload['plan_sha256'],'native_run_sha256':payload['native_run_sha256'],
        'new_native_groups':run_result['new_native_groups'],'native_run_elapsed_seconds':run_result['elapsed_seconds'],
        'worker_load_seconds':run_result['worker_load_seconds']}
    F.native.mixed.candidates.write_new(output/'COMPLETE.json',receipt)
    return receipt


def seal_saved_modes(output,plan,run_result,modes,chi2):
    expected=[(c['observation_id'],c['initial_mode_index']) for c in plan['cases']]
    actual=[(r['observation_id'],r['initial_mode_index']) for r in modes]
    W.require(actual==expected and len(actual)==len(set(actual))==plan['source_initial_mode_count'],
              'Do not seal partial or duplicate initial-mode processing.')
    mode_path=output/'mode-local-fits.json.gz'
    mode_payload={'kind':KIND,'fits':modes,'config':plan['config'],'plan_sha256':W.sha(output/'plan.json'),
        'native_run_sha256':W.sha(output/'RUN_COMPLETE.json'),'scope':'All initial modes, including unavailable results, without truth access.'}
    _write_new_gzip(mode_path,mode_payload)
    aggregated=[]
    for source in plan['initial_mode_census']:
        rows=[r for r in modes if r['observation_id']==source['observation_id']]
        W.require(len(rows)==source['initial_mode_count'],'An original observation lost an initial alternative.')
        dimensions=len(rows[0]['parameters']);fit=merge_observation_modes(rows,float(chi2.ppf(.95,dimensions)))
        if source.get('missing_hypotheses'):
            fit['status']='unknown_incomplete_topology_support'
            fit['missing_hypotheses']=source['missing_hypotheses']
        aggregated.append(fit)
    source=W.ROOT/plan['manifest_source'];canonical=W.ROOT/plan['canonical_fits_ref'];seal_path=W.ROOT/plan['canonical_seal_ref']
    payload={'kind':'gegi_direct_native_saved_validation_v1','fits':aggregated,'config':plan['config'],
        'status_counts':dict(Counter(r['status'] for r in aggregated)),
        'initial_modes':len(modes),'input_sha256':{ref:W.sha(source/ref) for ref in ('observations.json.gz','adc-windows.npz','frozen-blind-fits.json.gz')},
        'mode_results':{'ref':mode_path.relative_to(W.ROOT).as_posix(),'sha256':W.sha(mode_path)},
        'native_run':{'ref':(output/'RUN_COMPLETE.json').relative_to(W.ROOT).as_posix(),'sha256':W.sha(output/'RUN_COMPLETE.json')},
        'source_sha256':plan['source_sha256'],'scope':'Every original ADC and all initial modes retained. This file was sealed before truth scoring; repeated phases are not independent physical positions.'}
    _write_new_gzip(canonical,payload)
    unavailable=sum(not row['alternatives'] for row in modes)
    seal={'kind':'gegi_direct_native_validation_seal_v1','status':'sealed_all_initial_modes_processed',
        'expected_observation_ids':[r['observation_id'] for r in plan['initial_mode_census']],
        'expected_initial_modes':len(expected),'completed_modes':len(modes),'aggregated_rows':len(aggregated),
        'unavailable_mode_count':unavailable,'fits_sha256':W.sha(canonical),
        'input_binding':{ref:{'ref':(source/ref).relative_to(W.ROOT).as_posix(),'sha256':W.sha(source/ref)}
                         for ref in ('observations.json.gz','adc-windows.npz','frozen-blind-fits.json.gz')},
        'mode_results':payload['mode_results'],'mode_census':[{'observation_id':r['observation_id'],
            'initial_mode_index':r['initial_mode_index'],'completion_status':r['status'],
            'completion_sha256':F.storage.sha(F.storage.encoded(r))} for r in modes],
        'producer_sha256':{('tools/'+ref):h for ref,h in plan['source_sha256'].items()},'native_run':payload['native_run'],
        'scope':'Processing completion includes explicit unavailable modes and does not claim that every observation was reconstructed.'}
    if seal_path.exists():W.require(F.storage.encoded(W.read(seal_path))==F.storage.encoded(seal),'Existing validation seal changed.')
    else:F.native.mixed.candidates.write_new(seal_path,seal)
    receipt={'kind':KIND,'status':'all_initial_modes_processed','observations':len(aggregated),'initial_modes':len(modes),
        'unavailable_mode_count':unavailable,'state_counts':dict(Counter(r['status'] for r in aggregated)),
        'mode_state_counts':dict(Counter(r['status'] for r in modes)),
        'optimization_state_counts':dict(Counter(r['optimization_status'] for r in modes)),
        'fits_ref':canonical.relative_to(W.ROOT).as_posix(),'fits_sha256':W.sha(canonical),
        'seal_ref':seal_path.relative_to(W.ROOT).as_posix(),'seal_sha256':W.sha(seal_path),
        'mode_results':payload['mode_results'],'native_run':payload['native_run'],'new_native_groups':run_result['new_native_groups'],
        'native_run_elapsed_seconds':run_result['elapsed_seconds'],'worker_load_seconds':run_result['worker_load_seconds'],
        'plan_sha256':W.sha(output/'plan.json')}
    F.native.mixed.candidates.write_new(output/'COMPLETE.json',receipt);return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','prepare-saved','run','finalize'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--control-prefix',type=Path);parser.add_argument('--candidate-prefix',type=Path)
    parser.add_argument('--source',type=Path);parser.add_argument('--center-calibration',type=Path)
    parser.add_argument('--max-steps',type=int,default=3);parser.add_argument('--scaled-gradient-inf-tol',type=float,default=1e-3)
    parser.add_argument('--relative-chi2-tol',type=float,default=1e-6);parser.add_argument('--scaled-step-tol',type=float,default=1e-3);args=parser.parse_args()
    config={key:getattr(args,key) for key in DEFAULT_CONFIG}
    result=prepare(args.output,args.control_prefix,args.candidate_prefix,config) if args.stage=='prepare' else prepare_saved(args.output,args.source,args.center_calibration,config) if args.stage=='prepare-saved' else run(args.output) if args.stage=='run' else finalize(args.output)
    print(json.dumps({k:v for k,v in result.items() if k!='cases'}|{'cases':result.get('cases') if args.stage!='run' else
        [{k:r[k] for k in ('case_id','optimization_status','stop_reason','native_weighted_residual_rms')} for r in result['cases']]},allow_nan=False))


if __name__=='__main__':main()
