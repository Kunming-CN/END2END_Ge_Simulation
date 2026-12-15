"""Control adapter for isolated and continuous GeGI measurements at three fixed poses."""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import re

from local_ui_jobs import safe_path
import scenario_workflow as W

PROFILE = '.local/gegi-saved-inputs/three-view.json'
PROFILES = {'marginal':PROFILE,'paired':'.local/gegi-saved-inputs/three-view-paired.json',
            'cascade':'.local/gegi-saved-inputs/three-view-cascade.json',
            'matched':'.local/gegi-saved-inputs/three-view-matched.json',
            'stream':'.local/gegi-saved-inputs/three-view-stream.json',
            'prediction':'.local/gegi-saved-inputs/three-view-prediction.json',
            'spatial':'.local/gegi-saved-inputs/three-view-spatial.json',
            'mixed':'.local/gegi-saved-inputs/three-view-mixed.json'}
PREFIX = '.local/gegi-saved-inputs/three-view-mixed-prefix.json'
BA_CLOCK = '.local/gegi-saved-inputs/three-view-ba-clock.json'
RADIAL = '.local/gegi-saved-inputs/three-view-radial.json'
CS_DELAYS = '.local/gegi-saved-inputs/three-view-cs-delays.json'
CS_COMMON = '.local/gegi-saved-inputs/three-view-cs-common.json'
CS_ACTIVITY = '.local/gegi-saved-inputs/three-view-cs-activity.json'
PORTABLE = '.local/gegi-saved-inputs/three-view-activity-model.json'
PORTABLE_KIND = 'gegi_cs_activity_model_v1'
OUTPUTS = '.local/gegi-observations'
KIND = 'gegi_three_view_control_v1'
POSES = ('a','b_minus','b_plus')
INPUTS = ('calibration','limits','reference')
ID = re.compile('[0-9a-f]{64}')


def measurement(raw):
    """Keep only the experimental fields. The estimation routines never receive labels."""
    W.require(type(raw) is dict and raw.get('kind')=='gegi_measured_mark_range_v1_observation'
              and type(raw.get('views')) is dict and set(raw['views'])==set(POSES),
              'Use an isolated observation with views a, b_minus and b_plus.')
    seconds = raw.get('seconds')
    W.require(type(seconds) in (float,int) and 0<seconds<math.inf,
              'Specify the same positive exposure in seconds for every view.')
    views = {}
    for name in POSES:
        view = raw['views'][name]
        W.require(type(view) is dict and type(view.get('unknown')) is int and view['unknown']>=0
                  and type(view.get('triggers')) is list,
                  f'Provide a trigger list and a nonnegative unknown count for {name}.')
        triggers = []
        for i,item in enumerate(view['triggers'],1):
            W.require(type(item) is dict and 'energy_keV' in item,
                      f'Provide energy_keV or null for {name} trigger {i}.')
            e,guard = item['energy_keV'],item.get('guard')
            flags,ids = item.get('energy_flags'),item.get('first_step_contacts')
            W.require((e is None or type(e) in (float,int) and -math.inf<e<math.inf)
                      and type(flags) is list and all(type(f) is str for f in flags)
                      and type(guard) is bool and ('guard_collection' not in flags or guard)
                      and type(ids) is list and all(type(c) is int and 1<=c<=34 for c in ids)
                      and len(set(ids))==len(ids),
                      f'Check energy, flags, guard and unique contacts 1–34 for {name} trigger {i}.')
            triggers.append(dict(first_step_contacts=ids,energy_keV=e,guard=guard,energy_flags=flags))
        views[name] = dict(unknown=view['unknown'],triggers=triggers)
    return dict(kind=raw['kind'],seconds=seconds,views=views)


def asset(root,ref):
    W.require(ref['ref'].startswith('.local/'),'Keep measured calibration files in .local.')
    path = safe_path(root,ref['ref'])
    W.require(W.sha(path)==ref['sha256'],'Three-view calibration changed. Link its matching files again.')
    return path


def preserve(path,value):
    # A synced project folder may not support the hard links used by write(fresh=True).
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(W.encoded(value)+b'\n')
    W.require(W.read(path)==value,'Preserve the existing three-view file. Its contents differ.')


def link(calibration,limits,reference):
    """Link three installed data products by content without copying training rows."""
    files = {}
    for k,path in zip(INPUTS,(calibration,limits,reference),strict=True):
        ref = dict(ref=path.absolute().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
        asset(W.ROOT,ref)
        files[k] = ref
    cal,band,bg = map(W.read,(calibration,limits,reference))
    paired = band['kind']=='gegi_paired_trigger_region_v1_calibration'
    original = band['original_sha256'] if paired else files['limits']['sha256']
    W.require(cal['kind']=='gegi_position_mark_range_v1_calibration' and 'aligned' in cal
              and (paired or band['kind']=='gegi_position_region_v1_calibration')
              and bg['kind']=='gegi_background_test_v1_reference'
              and band['source']['sha256']==files['calibration']['sha256']==bg['calibration']['sha256']
              and bg['limits']['sha256']==original,
              'Use the aligned calibration, its simultaneous bounds and matching Ba reference.')
    for item in (cal,band,bg):
        source = item['producer']
        W.require(source['ref'].startswith('tools/') and W.sha(safe_path(W.ROOT,source['ref']))==source['sha256'],
                  'Use calibration files from the matching software version.')
    path = safe_path(W.ROOT,PROFILES['paired' if paired else 'marginal'])
    data = dict(kind=KIND+'_inputs',files=files)
    preserve(path,data)


def link_cascade(path):
    """The isolated cascade intervals have their own self-contained response."""
    ref = dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    data = W.read(asset(W.ROOT,ref))
    W.require(data['kind']=='gegi_direct_pair_response_v1_calibration',
              'Select the simultaneous direct-pair calibration.')
    for name in ('producer','solver'):
        item = data[name]
        W.require(item['ref'].startswith('tools/') and W.sha(safe_path(W.ROOT,item['ref']))==item['sha256'],
                  'Use the matching cascade response and paired solver.')
    preserve(safe_path(W.ROOT,PROFILES['cascade']),dict(kind=KIND+'_inputs',files=dict(limits=ref)))


def link_stream(path,method='stream'):
    import gegi_observed_stream_range as stream
    ref = stream.bind(path)
    files = {}
    if method=='mixed':
        import gegi_spatial_mixed_response as mixed
        files,template = mixed.linked(ref)
        preserve(safe_path(W.ROOT,PROFILES[method]),dict(kind=KIND+'_'+method,files=files,template=template))
        return
    if method=='spatial':
        import gegi_spatial_stream_control as spatial
        files = dict(prediction=ref,calibration=W.read(asset(W.ROOT,ref))['calibration'])
        preserve(safe_path(W.ROOT,PROFILES[method]),dict(kind=KIND+'_'+method,files=files,
                 template=spatial.template(files)))
        return
    if method=='prediction':
        files['prediction'] = ref
        params = W.read(asset(W.ROOT,ref))
        W.require(params['kind']=='gegi_stream_prediction_v1'
                  and params['producer']==stream.bind(W.ROOT/'tools/gegi_stream_prediction.py'),
                  'Use a matching whole-record prediction calibration.')
        ref = params['calibration']
    files['calibration'] = ref
    cal = W.read(asset(W.ROOT,ref))
    W.require(cal['kind']==stream.CALIBRATION and cal['producer']==stream.bind(W.ROOT/'tools/gegi_stream_mark_calibration.py'),
              'Use the matching full-duration continuous calibration.')
    data = W.read(asset(W.ROOT,cal['prepared']))
    clock = W.read(asset(W.ROOT,data['clock']))
    response = W.read(asset(W.ROOT,cal['response']))
    asset(W.ROOT,clock['matrix'])
    W.require(clock['matrix']==response['matrix'] and cal['live_ns']==clock['live_ns']
              and cal['exposure_ns']==clock['exposure_ns'],'Match the detector poses and continuous clocks.')
    preserve(safe_path(W.ROOT,PROFILES[method]),dict(kind=KIND+'_'+method,files=files,
             template=stream.template(cal['prepared'])))


def link_prefix(path):
    import gegi_observed_stream_range as stream
    ref = stream.bind(path)
    model = W.read(asset(W.ROOT,ref))
    settings = W.read(safe_path(W.ROOT,PROFILES['mixed']))
    W.require(model['kind']=='gegi_spatial_prefix_calibration_v1'
              and model['producer']==stream.bind(W.ROOT/'tools/gegi_spatial_prefix_calibration.py')
              and model['timeline']==settings['files']['timeline'],'Use the installed mixed training timelines.')
    preserve(safe_path(W.ROOT,PREFIX),ref)


def link_ba_clock(path):
    import gegi_observed_stream_range as stream
    ref = stream.bind(path)
    model = W.read(asset(W.ROOT,ref))
    W.require(model['kind']=='gegi_spatial_background_clock_v1'
              and model['producer']==stream.bind(W.ROOT/'tools/gegi_spatial_background_clock.py')
              and model['mixed']==W.read(safe_path(W.ROOT,PREFIX)),
              'Link the matching mixed clock comparison first.')
    preserve(safe_path(W.ROOT,BA_CLOCK),ref)


def link_radial(path):
    import gegi_observed_stream_range as stream
    ref = stream.bind(path)
    model = W.read(asset(W.ROOT,ref))
    records = W.read(asset(W.ROOT,model['radial']))
    profile = W.read(safe_path(W.ROOT,PROFILES['mixed']))
    W.require(model['kind']=='gegi_spatial_radial_response_v1'
              and model['producer']==stream.bind(W.ROOT/'tools/gegi_spatial_radial_response.py')
              and records['producer']==stream.bind(W.ROOT/'tools/gegi_spatial_radial_records.py')
              and records['timeline']==profile['files']['timeline'],
              'Use the radial response for the linked mixed timelines.')
    preserve(safe_path(W.ROOT,RADIAL),ref)


def link_delays(path):
    import gegi_cs_delay_response as delays
    ref = delays.bind(path)
    model = W.read(asset(W.ROOT,ref))
    mixed = W.read(safe_path(W.ROOT,PROFILES['mixed']))
    clock = delays.read(delays.read(mixed['files']['paired'])['clock'])
    W.require(model['kind']==delays.KIND and model['inventory']==clock['inventory']
              and model['producer']==delays.bind(Path(delays.__file__))
              and model['exposure_ns']==clock['exposure_ns'] and model['live_ns']==clock['live_ns'],
              'Use the calibrated Cs delay response for these detector poses.')
    # expm1 can round differently on the transport and Control platforms.
    expected = delays.project(model,model['reference_Bq'])
    saved = model['reference']
    for a,b in zip([*expected['views'],expected['combined']],[*saved['views'],saved['combined']],strict=True):
        for k in ('probability','upper'):
            W.require(math.isclose(a[k],b[k],rel_tol=1e-15),'Keep the calibrated deposit probabilities.')
            a[k] = b[k]
    W.require(expected==saved,'Keep the calibrated family rates, coordinates and counts.')
    preserve(safe_path(W.ROOT,CS_DELAYS),ref)


def link_cs_common(path):
    from gegi_observed_stream_range import bind
    ref = bind(path)
    model = W.read(asset(W.ROOT,ref))
    mixed = W.read(safe_path(W.ROOT,PROFILES['mixed']))
    W.require(model['kind']=='gegi_cs_family_timeline_v1'
              and model['producer']==bind(W.ROOT/'tools/gegi_cs_family_timeline.py')
              and model['delays']==W.read(safe_path(W.ROOT,CS_DELAYS))
              and model['timeline']==mixed['files']['timeline'],
              'Use the common readout for the linked Cs calibration and training schedules.')
    preserve(safe_path(W.ROOT,CS_COMMON),ref)


def link_cs_activity(path):
    from gegi_observed_stream_range import bind
    ref = bind(path)
    model = W.read(asset(W.ROOT,ref))
    files = W.read(safe_path(W.ROOT,PROFILES['mixed']))['files']
    W.require(model['kind']=='gegi_cs_activity_transfer_v1'
              and model['producer']==bind(W.ROOT/'tools/gegi_cs_activity_transfer.py')
              and model['common']==W.read(safe_path(W.ROOT,CS_COMMON))
              and all(model[k]==files[k] for k in ('paired','transfer')),
              'Use the Cs activity support for these paired training schedules.')
    preserve(safe_path(W.ROOT,CS_ACTIVITY),ref)


def observation_profile(root,method):
    path = safe_path(root,PROFILES[method])
    if method=='mixed' and not path.is_file():
        model = safe_path(root,PORTABLE)
        W.require(model.is_file(),'Install the matching three-view calibration first.')
        data = W.read(model)
        W.require(data['kind']==PORTABLE_KIND and data.pop('content_sha256')==W.digest(data),
                  'Use the original three-view activity model.')
        ref = dict(ref=PORTABLE,sha256=W.sha(model))
        return dict(files=dict(cs_activity=ref),template=data['template'],segments=data['segments'],
                    equilibrium_Bq=data['cs_Bq'] if 'forward' in data else None)
    W.require(path.is_file(),'Install the matching three-view calibration first.')
    return W.read(path)


def observation_files(root,method,profile,raw=None):
    files = dict(profile['files'])
    if set(files)=={'cs_activity'}:
        W.require(isinstance(raw,dict) and (raw.get('fit_activities') is True
                  or (profile['equilibrium_Bq'] is not None and 'cs_equilibrium_Bq' in raw)),
                  'Use the installed activity template. Supplied rates require the equilibrium prediction model.')
        return files
    if method=='mixed':
        for key,path in (('prefix',PREFIX),('ba_clock',BA_CLOCK),('radial_response',RADIAL)):
            link = safe_path(root,path)
            if link.is_file():
                files[key] = W.read(link)
        link = safe_path(root,CS_DELAYS)
        estimate = isinstance(raw,dict) and raw.get('fit_activities') is True
        if isinstance(raw,dict) and ('cs_equilibrium_Bq' in raw or estimate) and link.is_file():
            files['cs_delays'] = W.read(link)
            common = safe_path(root,CS_COMMON)
            if common.is_file():
                files['cs_common'] = W.read(common)
                activity = safe_path(root,CS_ACTIVITY)
                if activity.is_file():
                    files['cs_activity'] = W.read(activity)
        if estimate:
            W.require('cs_activity' in files,'Install the common Cs activity transfer to fit unknown activities.')
    return files


def link_blank(path):
    ref = dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    blank = W.read(asset(W.ROOT,ref))
    cal = W.read(asset(W.ROOT,blank['calibration']))
    W.require(blank['kind']=='gegi_matched_background_v1_blank'
              and cal['kind']=='gegi_direct_pair_response_v1_calibration'
              and blank['transfer']=='equal_initial_barium_law_and_exposure',
              'Select a measured equal-exposure barium blank and its cascade calibration.')
    for source in (blank['producer'],cal['producer'],cal['solver']):
        W.require(source['ref'].startswith('tools/') and W.sha(safe_path(W.ROOT,source['ref']))==source['sha256'],
                  'Use the matching blank and calibrated solver.')
    preserve(safe_path(W.ROOT,PROFILES['matched']),dict(kind=KIND+'_matched',
             files=dict(limits=blank['calibration'],blank=ref)))


def matched_measurement(raw,blank):
    clean = measurement(raw)
    clocks = raw.get('signal_exposures')
    W.require(raw.get('transfer')==blank['transfer'] and clean['seconds']==blank['seconds']
              and isinstance(clocks,list) and len(clocks)>=3 and all(type(k) is str and k for k in clocks)
              and len(set(clocks))==len(clocks) and set(clocks).isdisjoint(blank['exposures']),
              'Use distinct signal exposures and the same initial Ba law and duration as the matched blank.')
    return dict(clean,transfer=blank['transfer'],signal_exposures=clocks)


def directory(root,key):
    W.require(type(key) is str and ID.fullmatch(key),'Select a saved three-view observation.')
    return safe_path(root,OUTPUTS+'/'+key)


def identity(raw,files):
    return W.digest(dict(kind=KIND,measurement=raw,files={k:v['sha256'] for k,v in files.items()}))


def options(root):
    output = safe_path(root,OUTPUTS)
    rows = []
    if output.is_dir():
        for item in output.iterdir():
            if not ID.fullmatch(item.name):
                continue
            receipt = safe_path(root,OUTPUTS+'/'+item.name+'/COMPLETE.json')
            if receipt.is_file():
                entry = W.read(receipt)
                rows.append(dict(id=item.name,created=entry['created'],observed=entry['observed'],
                                 method=entry.get('method','marginal')))
    methods = [key for key in ('paired','cascade','marginal','stream','prediction','spatial','mixed','matched')
               if safe_path(root,PROFILES[key]).is_file()]
    compact = 'mixed' not in methods and safe_path(root,PORTABLE).is_file()
    if compact:
        methods.append('mixed')
    reply = dict(ready=bool(methods),methods=methods,saved=sorted(rows,key=lambda r:r['created'],reverse=True))
    for method in ('stream','prediction','spatial','mixed'):
        if method in methods:
            profile = observation_profile(root,method)
            reply[method+'_template'] = profile['template']
            if profile.get('equilibrium_Bq') is not None:
                del reply['mixed_template']['ba_initial_per_s']
                reply['mixed_template']['cs_equilibrium_Bq'] = profile['equilibrium_Bq']
    delays = safe_path(root,CS_DELAYS)
    if compact:
        from gegi_spatial_mixed_response import fit_template
        reply['activity_fit_template'] = fit_template(reply['mixed_template'])
        reply['common_only'] = 'cs_equilibrium_Bq' in reply['mixed_template']
        reply['activity_only'] = not reply['common_only']
        if reply['activity_only']:
            reply['mixed_template'] = reply['activity_fit_template']
    elif 'mixed' in methods and delays.is_file():
        model = W.read(asset(root,W.read(delays)))
        reply['cs_delay_reference'] = dict(model['reference'],cs_Bq=model['reference_Bq'])
        if safe_path(root,CS_COMMON).is_file() and safe_path(root,CS_ACTIVITY).is_file():
            from gegi_spatial_mixed_response import fit_template
            reply['activity_fit_template'] = fit_template(reply['mixed_template'])
    if 'matched' in methods:
        ref = W.read(safe_path(root,PROFILES['matched']))['files']['blank']
        path = safe_path(root,ref['ref'])
        if path.is_file() and W.sha(path)==ref['sha256']:
            blank = W.read(path)
            reply['blank'] = {k:blank[k] for k in ('seconds','transfer','exposures')}
        else:
            methods.remove('matched')
            reply['ready'] = bool(methods)
    return reply


def results(root,key):
    directory(root,key)
    def file(name):
        return safe_path(root,OUTPUTS+'/'+key+'/'+name)
    receipt = W.read(file('COMPLETE.json'))
    W.require(receipt['id']==key and receipt['result_sha256']==W.sha(file('result.json'))
              and receipt['observation_sha256']==W.sha(file('observation.json')),
              'Saved observation or result changed. Preserve this analysis.')
    return dict(receipt=receipt,result=W.read(file('result.json')))


def measured_patterns(root,key):
    """Read just the normalized measurement of a saved analysis, without requiring its calibration."""
    folder = directory(root,key)
    receipt = W.read(safe_path(folder,'COMPLETE.json'))
    path = safe_path(folder,'observation.json')
    W.require(receipt['id']==key and receipt.get('method') in ('mixed','spatial')
              and receipt['observation_sha256']==W.sha(path),'Use a saved measurement with cone patterns.')
    return pattern_file(W.read(path))


def pattern_file(source):
    import gegi_spatial_stream_control as spatial
    fields = ('calibration_input_sha256','prediction_sha256','poses_mm','rotation_y_deg','initial_ba_mm',
              'exposure_ns','live_time_ns','labels','views')
    result = {k:source[k] for k in fields}
    # The mixed reader retains signed intersections. A cone-only record can contain labels alone.
    for k in ('timeline_sha256','sample_period_ns','phase_ns','context_limit'):
        if k in source:
            result[k] = source[k]
    return dict(result,kind=spatial.KIND+'_input')


def import_patterns(root,request,template):
    """Reuse measured cards only. The requested analysis supplies its own activity fields."""
    import gegi_spatial_mixed_response as mixed
    W.require(('saved' in request)!=('measurement_json' in request),
              'Select one saved observation or one measured pattern file.')
    if 'saved' in request:
        source = measured_patterns(root,request['saved'])
    else:
        W.require(isinstance(request['measurement_json'],str),'Choose an observation JSON file.')
        source = W.decode_json(request['measurement_json'])
    W.require(isinstance(source,dict) and source.get('kind') in (template['kind'],mixed.spatial.KIND+'_input'),
              'Select a three-view cone pattern or mixed-source observation JSON.')
    metadata = mixed.fit_template(template)
    # A cone-pattern export predates the explicit mixed electronics fields.
    # Its prediction digest binds the calibration, geometry, labels and exposure.
    clock = ('timeline_sha256','sample_period_ns','phase_ns','context_limit')
    for key,value in metadata.items():
        if key in ('views','kind','fit_activities'):
            continue
        if key in clock and key not in source and source['kind']==mixed.spatial.KIND+'_input':
            continue
        W.require(source.get(key)==value,'Measurement differs from the installed calibration at '+key+'.')
    metadata['views'] = source.get('views')
    if request.get('fit_activities') is True:
        W.require(not {'co_Bq','cs_equilibrium_Bq','ba_initial_per_s'}&request.keys(),
                  'Omit source rates for an unknown-activity fit.')
        return metadata
    del metadata['fit_activities']
    return dict(metadata,co_Bq=request.get('co_Bq'),cs_equilibrium_Bq=request.get('cs_equilibrium_Bq'))


def analyze(studies,raw,method='marginal'):
    """Reserve the existing workflow while the installed scientific Python runs."""
    root,workflow = studies.root,studies.workflow
    settings = observation_profile(root,method)
    if method=='mixed' and isinstance(raw,dict):
        import gegi_spatial_stream_control as spatial
        if raw.get('kind')=='gegi_import_patterns_v1':
            raw = import_patterns(root,raw,settings['template'])
        elif raw.get('kind')==spatial.KIND+'_input':
            raise W.ControlError('This file has no activity settings. Choose Fit unknown activities or Predict at supplied activities.')
    files = observation_files(root,method,settings,raw)
    if method=='mixed':
        import gegi_spatial_mixed_response as mixed
        clean = mixed.clean(raw,settings['template'],files,segments=settings.get('segments'))
    elif method=='spatial':
        import gegi_spatial_stream_control as spatial
        clean = spatial.clean(raw,settings['template'])
    elif method in ('stream','prediction'):
        import gegi_observed_stream_range as stream
        clean = stream.clean(raw,settings['template'])
    elif method=='matched':
        clean = matched_measurement(raw,W.read(asset(root,files['blank'])))
    else:
        clean = measurement(raw)
    key = identity(clean,files)
    folder = directory(root,key)
    with workflow._lock:
        if (folder/'COMPLETE.json').exists():
            return results(root,key)
        workflow._idle()
        workflow._active = 'three-view-'+key
    try:
        with W.execution_lease(root):
            W.verify_dispatch_reservations(None,root)
            for ref in files.values():
                asset(root,ref)
            folder.mkdir(parents=True,exist_ok=True)
            obs = safe_path(root,OUTPUTS+'/'+key+'/observation.json')
            preserve(obs,clean)
            argv = W.transport_prefix(root)+['env','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1',
                    'python','-B','../tools/gegi_observation_control.py','estimate',key,'--method',method]
            log = safe_path(root,OUTPUTS+'/'+key+'/worker.log')
            with log.open('a',encoding='utf-8') as stream:
                result = studies.runner(argv,cwd=root,env=os.environ.copy(),on_output=stream.write,
                                        on_spawn=lambda pid,identity:None)
            W.require(result['exit_code']==0,'Analysis failed. Inspect '+log.relative_to(root).as_posix())
            return results(root,key)
    finally:
        with workflow._lock:
            workflow._active = None


def paired_fit(paths,observed):
    """Use one known-trigger fit and the paired projection on the same observation."""
    import gegi_paired_trigger_region as paired
    model,band,raw = map(W.read,(paths['calibration'],paths['limits'],observed))
    point_model = paired.base.estimator
    W.require(band['source']['sha256']==W.sha(paths['calibration'])
              and model['producer']==paired.base.bind(Path(point_model.__file__)),
              'Use matching aligned and paired calibrations.')
    point = point_model.infer(model,raw)
    bounds = paired.infer(band,raw)
    W.require(point['unknown']==[v['unknown'] for v in bounds['observations']]
              and point['observed']==[sum(v['marks'].values()) for v in bounds['observations']],
              'Use the same observed and unresolved records for both estimates.')
    return dict(kind=KIND+'_paired',producer=paired.base.bind(Path(__file__)),point=point,
                observation_sha256=W.sha(observed),region_sha256=W.sha(paths['limits']),
                calibration_sha256=W.sha(paths['calibration']),decision=bounds['decision'],region=bounds)


def estimate(key,method='marginal'):
    root = W.ROOT
    folder = directory(root,key)
    observed = safe_path(root,OUTPUTS+'/'+key+'/observation.json')
    raw = W.read(observed)
    files = observation_files(root,method,observation_profile(root,method),raw)
    required = {'cascade':('limits',),'stream':('calibration',),'prediction':('calibration','prediction'),
                'spatial':('calibration','prediction'),'mixed':tuple(files),
                'matched':('limits','blank')}.get(method,INPUTS)
    paths = {k:asset(root,files[k]) for k in required}
    W.require(identity(raw,files)==key,'The observation or selected calibration changed.')
    dest = folder/'result.json'
    def complete(counts):
        W.write(folder/'COMPLETE.json',dict(kind=KIND,id=key,method=method,created=W.utc(),observed=counts,
                observation_sha256=W.sha(observed),result_sha256=W.sha(dest),worker_sha256=W.sha(__file__)))
    if method in ('stream','prediction','spatial','mixed'):
        if not dest.exists():
            if method=='mixed':
                from gegi_spatial_mixed_response import infer
                result = infer(files,observed)
            elif method=='spatial':
                from gegi_spatial_stream_control import infer
                result = infer(files,observed)
            elif method=='prediction':
                from gegi_stream_prediction_region import infer
                result = infer(files['prediction'],observed)
            else:
                from gegi_observed_stream_range import infer
                result = infer(files['calibration'],observed)
            W.write(dest,dict(result,id=key))
        report = W.read(dest)
        W.require(report['id']==key and report['observation_sha256']==W.sha(observed)
                  and all(report[k]==files[k] for k in paths),'Resume the same continuous measurement.')
        return complete([v['committed'] for v in report['views']])
    import gegi_joint_position as joint
    import gegi_background_test as background
    if not dest.exists():
        cal = W.read(paths['limits'])
        profiles = {k:[dict(distance_mm=n['distance_mm']) for n in p['nodes']]
                    for k,p in cal['profiles'].items()}
        if method=='matched':
            import gegi_matched_background as matched
            blank = W.read(paths['blank'])
            bounds = matched.infer(cal,blank,matched_measurement(W.read(observed),blank))
            fit = dict(kind=KIND+'_matched',region=bounds,decision=bounds['decision'],
                       observation_sha256=W.sha(observed),region_sha256=files['limits']['sha256'],
                       blank_sha256=files['blank']['sha256'])
        elif method=='cascade':
            import gegi_direct_pair_response as cascade
            bounds = cascade.infer(cal,W.read(observed))
            fit = dict(kind=KIND+'_cascade',region=bounds,decision=bounds['decision'],
                       observation_sha256=W.sha(observed),region_sha256=files['limits']['sha256'])
        else:
            fit = (paired_fit(paths,observed) if method=='paired' else
                   joint.infer(paths['calibration'],paths['limits'],observed))
            test = background.infer(paths['calibration'],W.read(paths['reference']),observed)
            W.require(fit['observation_sha256']==test['observation_sha256']==W.sha(observed)
                      and fit['point']['observed']==test['observed'] and fit['point']['unknown']==test['unknown'],
                      'Use identical isolated measurements for the two decisions.')
            fit.update(background=test,reference_sha256=files['reference']['sha256'])
        W.write(dest,dict(fit,id=key,profiles=profiles))
    report = W.read(dest)
    fields = {'limits':'region_sha256','reference':'reference_sha256','calibration':'calibration_sha256','blank':'blank_sha256'}
    W.require(report['id']==key and report['observation_sha256']==W.sha(observed)
              and all(report[fields[k]]==files[k]['sha256'] for k in paths),
              'Resume the same measurement and calibration.')
    complete([sum(v['marks'].values()) for v in report['region']['observations']])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode',required=True)
    setup = commands.add_parser('link')
    for field in INPUTS:
        setup.add_argument('--'+field,type=Path,required=True)
    commands.add_parser('link-cascade').add_argument('--limits',type=Path,required=True)
    commands.add_parser('link-stream').add_argument('--calibration',type=Path,required=True)
    commands.add_parser('link-prediction').add_argument('--prediction',type=Path,required=True)
    commands.add_parser('link-spatial').add_argument('--prediction',type=Path,required=True)
    commands.add_parser('link-mixed').add_argument('--timeline',type=Path,required=True)
    commands.add_parser('link-prefix').add_argument('--prefix',type=Path,required=True)
    commands.add_parser('link-ba-clock').add_argument('--clock',type=Path,required=True)
    commands.add_parser('link-radial').add_argument('--response',type=Path,required=True)
    commands.add_parser('link-cs-delays').add_argument('--response',type=Path,required=True)
    commands.add_parser('link-cs-common').add_argument('--timeline',type=Path,required=True)
    commands.add_parser('link-cs-activity').add_argument('--transfer',type=Path,required=True)
    commands.add_parser('link-blank').add_argument('--blank',type=Path,required=True)
    run = commands.add_parser('estimate')
    run.add_argument('id')
    run.add_argument('--method',choices=tuple(PROFILES),default='marginal')
    args = parser.parse_args()
    if args.mode=='link':
        link(args.calibration,args.limits,args.reference)
    elif args.mode=='link-cascade':
        link_cascade(args.limits)
    elif args.mode=='link-stream':
        link_stream(args.calibration)
    elif args.mode=='link-prediction':
        link_stream(args.prediction,'prediction')
    elif args.mode=='link-spatial':
        link_stream(args.prediction,'spatial')
    elif args.mode=='link-mixed':
        link_stream(args.timeline,'mixed')
    elif args.mode=='link-prefix':
        link_prefix(args.prefix)
    elif args.mode=='link-ba-clock':
        link_ba_clock(args.clock)
    elif args.mode=='link-radial':
        link_radial(args.response)
    elif args.mode=='link-cs-delays':
        link_delays(args.response)
    elif args.mode=='link-cs-common':
        link_cs_common(args.timeline)
    elif args.mode=='link-cs-activity':
        link_cs_activity(args.transfer)
    elif args.mode=='link-blank':
        link_blank(args.blank)
    else:
        estimate(args.id,args.method)
