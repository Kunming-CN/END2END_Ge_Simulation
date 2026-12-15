"""Link scored holdouts to the saved observation after inference."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import median

import gegi_observation_control as control
from local_ui_jobs import ControlError, safe_path

W = control.W
EXTENSIONS = '.local/gegi-saved-inputs/open-readouts.json'
PARALLAX = '.local/gegi-saved-inputs/spatial-response.json'
TRANSFER = '.local/gegi-saved-inputs/spatial-transfer.json'
ORIGINS = '.local/gegi-saved-inputs/spatial-origins.json'
AXIS_RESULT = '.local/gegi-saved-inputs/spatial-axis-comparison.json'
ANGULAR_RESULT = '.local/gegi-saved-inputs/spatial-angular-endpoints.json'
ANGULAR_SCORE = '.local/gegi-saved-inputs/spatial-angular-score.json'
MIXED_WINDOWS = '.local/gegi-saved-inputs/spatial-mixed-windows.json'
MIXED_PREDICTION = '.local/gegi-saved-inputs/spatial-mixed-projection.json'


def spatial_gain_floor(view):
    """Lower bound on TV gain when all missing parents may give arbitrary marks."""
    near,far,_ = view['projections']
    def scaled(p):
        total = p['trigger_mass']+p['unknown_mass']
        return Counter({k:v/total for k,v in p['mass'].items()}),p['unknown_mass']/total
    a,u = scaled(near)
    b,v = scaled(far)
    # An untriggered share can be padded in the final conditional proportions.
    # Inside each center class, gain is min(sum positive, sum negative differences).
    # Either sign can lose at most the entire opposing unknown mass in that class.
    groups = {}
    for key in sorted(a.keys()|b.keys()):
        pair = groups.setdefault(key.split('/')[0],[0.,0.])
        delta = a[key]-b[key]
        pair[0] += max(0.,delta)
        pair[1] += max(0.,-delta)
    return math.fsum(max(0.,min(pos-v,neg-u)) for pos,neg in groups.values())


def spatial_summary(root,ref):
    """Keep raw events and per-parent projections out of the browser."""
    result = W.read(control.asset(root,ref))
    rows = []
    for view in result['views']:
        comparison = view['comparison']
        c = comparison['center']['tv']
        joint = comparison['joint']['tv']
        W.require(len(view['projections'])==3 and 0<=c<=1 and 0<=joint<=1
                  and math.isclose(joint,c+comparison['added_tv'],abs_tol=1e-12),
                  'Keep the centered and joint distributions together.')
        rows.append(dict(side=view['side'],pose=view['pose'],radius_mm=view['radius_mm'],
                         center=c,joint=joint,added=comparison['added_tv'],missing=comparison['unknown_tv_bound'],
                         gain_floor=spatial_gain_floor(view),vertex=comparison['vertex'],
                         triggers=[sum(p['counts'].values()) for p in view['projections']]))
    W.require(result['kind']=='gegi_spatial_parallax_v1' and len(rows)==6
              and {(r['side'],r['pose']) for r in rows}=={(s,p) for s in ('left','right') for p in range(3)},
              'Use the six paired spatial comparisons.')
    return rows


def spatial_uncertainty(root,study,ref):
    result = W.read(control.asset(root,ref))
    W.require(result['kind']=='gegi_spatial_transfer_v1' and result['study']==study
              and set(result['results'])=={'left','right'},'Match the calibration to its original spatial data.')
    return dict(confidence=result['confidence'],possible={k:v['status']=='common_split_possible'
                                                         for k,v in result['results'].items()})


def spatial_origins(root,study,ref,axis_ref=None):
    """Report geometry errors without exposing simulated photon labels to the estimator."""
    def load(link):
        return W.read(control.asset(root,link))
    result = load(ref)
    histories = load(load(result['declaration'])['histories'])
    cascade = load(load(histories['declaration'])['cascade'])
    W.require(result['kind']=='gegi_spatial_response_v1' and load(cascade['declaration'])['parallax']==study
              and result['columns'].keys()==cascade['columns'].keys(),'Keep the matching spatial calibration.')
    paired = load(axis_ref) if axis_ref else None
    if paired:
        W.require(paired['kind']=='gegi_spatial_axis_result_v1' and load(paired['declaration'])['reference']==ref
                  and paired['columns'].keys()==result['columns'].keys(),'Match the original reference geometry.')
    rows = []
    for key,col in result['columns'].items():
        summary = col['summary']
        n = summary['comparable']['count']
        W.require(summary['comparable']==cascade['columns'][key]['groups']['comparable']
                  and n==sum(summary['counts'].values())==len(col['rows']),'Preserve all calibration parents.')
        values = {k:v['median'] for k,v in summary['paired'].items()}
        rows.append(dict(source_mm=col['source_mm'],alternate_mm=col['alternate_mm'],parents=n,
                         counts=summary['counts'],fraction=summary['mass'].get('paired_geometry',0)/
                         summary['comparable']['mass'],medians=values))
        if paired:
            s = paired['columns'][key]['summary']
            W.require(s['n']==summary['counts'].get('paired_geometry',0)==sum(s['counts'].values()),
                      'Keep the original parents in the transverse comparison.')
            rows[-1]['transverse'] = s
    return rows


def angular_summary(root,study,ref):
    """Keep the four calibration centers distinct from observations and nonzero source support."""
    def load(link):
        return W.read(control.asset(root,link))
    result = load(ref)
    cal = load(load(result['declaration'])['calibration'])
    marks = load(load(cal['declaration'])['angular'])
    inputs = load(load(load(marks['declaration'])['inventory_axes'])['declaration'])
    original = load(load(study)['declaration'])
    axes = load(inputs['axes'])
    W.require(result['kind']=='gegi_spatial_endpoint_v1' and result['purpose']=='nominal_centers'
              and result['endpoints']==cal['endpoints'] and set(result['models'])=={'center','transverse'}
              and all(axes[k]==original[k] for k in ('sites','archive'))
              and inputs['background']==original['background'],'Use the same measured angular calibration.')
    points = result['endpoints']
    order = sorted(points,key=lambda k:(points[k]['side'],points[k]['distance_mm']))
    rows = []
    for model in ('center','transverse'):
        for k in order:
            row = result['models'][model][k]
            W.require(row['regions'].keys()==points.keys(),'Keep the four original endpoint tests.')
            positive = []
            for i,key in enumerate(order):
                fit = row['regions'][key]
                if fit['status'] in ('retained','background_permitted'):
                    upper = fit['co_Bq'][1]
                    if upper is None or upper>0:
                        positive.append(i)
            zeros = [[j,label] for j,view in enumerate(row['values'])
                     for label,x in zip(result['labels'],view,strict=True) if x==0]
            rows.append(dict(model=model,source=order.index(k),positive=positive,empty_cells=zeros,
                             background=row['zero_co_permitted'],undecided=row['undecided']))
    return dict(rows=rows,points=[dict(side=points[k]['side'],distance_mm=points[k]['distance_mm']) for k in order],
                seconds=result['seconds'],co_Bq=result['co_Bq'],mean_ba_per_s=result['mean_ba_per_s'],
                counts=marks['counts'],confidence=result['confidence'])


def angular_validation(root,ref,score_ref):
    def load(link):
        return W.read(control.asset(root,link))
    centers,score = load(ref),load(score_ref)
    result = load(score['estimates'])
    response = load(centers['declaration'])['calibration']
    W.require(score['kind']=='gegi_spatial_score_v1' and score['independent_exposures']==1
              and result['purpose']=='isolated_observation' and result['endpoints']==centers['endpoints']
              and load(result['declaration'])['calibration']==response==load(score['protocol'])['calibration']
              and result['seconds']==centers['seconds'] and score['source'] in centers['endpoints'].values(),
              'Match the separate angular observation to the original calibration.')
    points = centers['endpoints']
    order = sorted(points,key=lambda k:(points[k]['side'],points[k]['distance_mm']))
    rows = []
    for model in ('center','transverse'):
        r = score['models'][model]
        observed = result['models'][model]
        W.require(r['counts']==observed['values'] and r['unknown']==observed['missing']
                  and r['background_permitted']==observed['zero_co_permitted']
                  and [v['endpoint'] for v in r['known_only']]==observed['nominal_maxima'],
                  'Keep measured counts and the original location estimates.')
        maxima = [dict(point=order.index(v['endpoint']),error_mm=v['range_error_mm'],
                       co_Bq=v['co_Bq'],mean_ba_per_s=v['mean_ba_per_s']) for v in r['known_only']]
        rows.append(dict(model=model,best=maxima,positive=[order.index(k) for k in r['positive_co']],
                         undecided=r['undecided'],background=r['background_permitted'],
                         retains=r['true_point_possible'],counts=r['counts'],unknown=r['unknown']))
    W.require(rows[0]['unknown']==rows[1]['unknown'] and
              list(map(sum,rows[0]['counts']))==list(map(sum,rows[1]['counts'])),
              'Count both analyses as one independent measurement.')
    return dict(source=[points[k] for k in order].index(score['source']),rows=rows)


def mixed_summary(root,score_ref,links):
    """Join the two readings of the same decays only after both results have been sealed."""
    def load(link):
        return W.read(control.asset(root,link))
    score = load(score_ref)
    isolated = load(load(load(score['export'])['declaration'])['measurement'])
    fit,check = load(links['positions']),load(links['forward'])
    measured,history = load(fit['declaration']),load(check['declaration'])
    samples,record = load(measured['samples']),load(history['recording'])
    schedule = load(record['schedule'])
    inputs = load(schedule['declaration'])
    clocks = load(load(inputs['transport'])['co_schedule'])
    poses = {r['pose']:record['recordings'][r['id']] for r in clocks['exposures']}
    W.require(fit['kind']=='gegi_spatial_stream_positions_v1' and check['kind']=='gegi_spatial_window_response_v1'
              and measured['samples']==history['samples'] and inputs['cohort']==score['protocol']
              and inputs['transport']==isolated['transport'] and samples['live_time_ns']==record['live_time_ns']
              and samples['exposure_ns']==schedule['exposure_ns']
              and all(record['native'][k]==isolated[k+'_native'] for k in ('co','ba')),
              'Use the same mixed source clocks and native responses for both analyses.')
    rows,unavailable = [],Counter()
    residuals = {1:[],2:[]}
    for i,name in enumerate(('a','b_minus','b_plus')):
        view = samples['views'][name]
        result,forward = fit['views'][name],check['views'][name]
        source = poses[i]
        stop = view['input_watermark_ns'] if view['status']=='open' else samples['live_time_ns']
        W.require(all(source[k]==view[k]==result[k] for k in ('committed','count','status'))
                  and view['status']==forward['clock'] and stop==forward['stop_ns']
                  and view['input_watermark_ns']==result['input_watermark_ns']
                  and len(view['indices'])*len(samples['contact_ids'])==forward['codes']
                  and [(e['id'],e['window_span']) for e in view['events']]==
                      [(r['id'],r['window_span']) for r in result['rows']],
                  'Keep the original trigger roster and each open input watermark.')
        counts = Counter()
        for row in result['rows']:
            if row['status']!='conditional_positions':
                unavailable[row['status']] += 1
                counts['other'] += 1
                continue
            n = max(row['shape'])
            counts[n] += 1
            fits = [a['waveform']['fit'] for a in row['alternatives'] if 'waveform' in a]
            residuals[n].extend(f['projected_rms_V'] for f in fits)
            counts['boundary'] += any(f['boundary_parameters'] for f in fits)
        rows.append(dict(status=view['status'],stop_ns=stop,committed=view['committed'],count=view['count'],
                         rejected=len(view['events'])-view['committed'],missing=len(source['missing']),
                         single=counts[1],double=counts[2],other=counts['other'],boundary=counts['boundary'],
                         codes=forward['codes'],carried=forward.get('carried_above_one_code',0),
                         history_rms_V=forward.get('rms_V')))
    return dict(rows=rows,exposure_ns=samples['exposure_ns'],live_ns=samples['live_time_ns'],
                sigma_V=check['sigma_V'],unavailable=unavailable,
                median_rms_V=[median(v) if v else None for v in residuals.values()])


def mixed_projection(root,links,link):
    """Expose measured pattern totals and limits without interpreting an open clock as zero counts."""
    def load(ref):
        return W.read(control.asset(root,ref))
    result = load(link)
    prediction = load(result['prediction'])
    positions = load(links['positions'])
    geometry = load(prediction['geometry'])
    W.require(result['kind']=='gegi_spatial_stream_prediction_v1_observation'
              and result['positions']==links['positions'] and result['producer']==prediction['producer']
              and prediction['center']==load(positions['declaration'])['center']
              and prediction['settings']==positions['settings']
              and result['labels']==prediction['labels']==['neither','left','right','both','other'],
              'Match the measured site fits and the original joint angle categories.')
    complete,counts = [],[]
    for j,(name,view) in enumerate(zip(('a','b_minus','b_plus'),result['views'],strict=True)):
        observed = positions['views'][name]
        labels = Counter(r['label'] for r in view['patterns'])
        W.require(view['full_count']==observed['count'] and view['watermark_ns']==observed['input_watermark_ns']
                  and [p['id'] for p in view['patterns']]==[r['id'] for r in observed['rows'] if r['status']!='rejected_rise']
                  and view['confirmed']==[labels[k] for k in result['labels']]
                  and sum(view['confirmed'])==observed['committed']
                  and (view['projected'] is None)==(observed['count'] is None),
                  'Use only the complete views for full-record discrepancies.')
        if observed['count'] is not None:
            complete.append(j)
        counts.append(view['confirmed'])
    W.require(complete==result['complete_views'],'Retain the original full-view set.')
    report = result.get('completion_envelope') if len(complete)<3 else result
    output = dict(complete=complete,counts=counts,blocks=len(prediction['scores']),rank=prediction['rank'],
                  threshold=prediction['threshold'],outside=[len(p['outside']) for p in prediction['poses']])
    if report:
        output.update(profiles={k:[dict(distance_mm=p['distance_mm']) for p in v['nodes']]
                                for k,v in geometry['profiles'].items()},background=report['zero_co_in_support'],
                      regions={k:[dict(status=r['status'],distance_mm=r.get('distance_mm')) for r in rows]
                               for k,rows in report['regions'].items()})
    return output


def link_spatial(path,transfer=None,origins=None,axes=None,angular=None,angular_score=None,
                 mixed_windows=None,mixed_response=None,mixed_prediction=None):
    ref = dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    spatial_summary(W.ROOT,ref)
    if transfer:
        extra = dict(ref=transfer.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(transfer))
        spatial_uncertainty(W.ROOT,ref,extra)
    if origins:
        physical = dict(ref=origins.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(origins))
        comparison = dict(ref=axes.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(axes)) if axes else None
        spatial_origins(W.ROOT,ref,physical,comparison)
    if angular:
        response = dict(ref=angular.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(angular))
        angular_summary(W.ROOT,ref,response)
        if angular_score:
            score = dict(ref=angular_score.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(angular_score))
            angular_validation(W.ROOT,response,score)
    if mixed_windows:
        links = {key:dict(ref=p.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(p))
                 for key,p in [('positions',mixed_windows),('forward',mixed_response)]}
        mixed_summary(W.ROOT,score,links)
        if mixed_prediction:
            projection = dict(ref=mixed_prediction.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(mixed_prediction))
            mixed_projection(W.ROOT,links,projection)
    control.preserve(safe_path(W.ROOT,PARALLAX),ref)
    if angular:
        control.preserve(safe_path(W.ROOT,ANGULAR_RESULT),response)
        if angular_score:
            control.preserve(safe_path(W.ROOT,ANGULAR_SCORE),score)
            if mixed_windows:
                control.preserve(safe_path(W.ROOT,MIXED_WINDOWS),links)
                if mixed_prediction:
                    control.preserve(safe_path(W.ROOT,MIXED_PREDICTION),projection)
    if transfer:
        control.preserve(safe_path(W.ROOT,TRANSFER),extra)
    if origins:
        control.preserve(safe_path(W.ROOT,ORIGINS),physical)
        if axes:
            control.preserve(safe_path(W.ROOT,AXIS_RESULT),comparison)


def open_readouts(root,ref):
    """Report only committed changes against the matching original checkpoint."""
    def load(link):
        return W.read(control.asset(root,link))
    result = load(ref)
    cfg = load(result['declaration'])
    W.require(result['kind']=='gegi_unfinished_readout_v1'
              and set(result['parts'])=={v['key'] for v in cfg['views']},
              'Use the completed set of open readout extensions.')
    rows = []
    for view in cfg['views']:
        key = view['key']
        part = load(result['parts'][key])
        source = load(view['record'])
        old,x = source['recording'],part['extension']
        checkpoint = old['checkpoint']
        n = x['added_frames']
        W.require(part['declaration']==result['declaration'] and part['producer']==result['producer']
                  and part['view']==view and key==source.get('view',source.get('key'))
                  and old['status']==x['status']=='open' and old['count'] is x['count'] is None
                  and not x['terminal_complete'] and not checkpoint['finalized']
                  and old['committed']==x['previous_committed']==x['committed']-len(x['added_cards'])
                  and x['onset_ns']==checkpoint['input_watermark_ns']
                  and x['first_frame']==checkpoint['next_sample_index']
                  and len(x['new_codes'])==34 and all(len(c)==n for c in x['new_codes']),
                  'Match each extension to its unfinalized recording and the original ADC clock.')
        rows.append(dict(key=key,record=view['record'],frames=n,previous=old['committed'],
                         committed=x['committed'],onset_ns=x['onset_ns'],stop_ns=x['stop_ns'],
                         added=x['added_cards']))
    return rows


def link_extensions(path):
    ref = dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    open_readouts(W.ROOT,ref)
    control.preserve(safe_path(W.ROOT,EXTENSIONS),ref)


def options(root):
    reply = control.options(root)
    try:
        path = safe_path(root,PARALLAX)
        if path.is_file():
            ref = W.read(path)
            reply['spatial'] = spatial_summary(root,ref)
            transfer = safe_path(root,TRANSFER)
            if transfer.is_file():
                reply['spatial_calibration'] = spatial_uncertainty(root,ref,W.read(transfer))
            physical = safe_path(root,ORIGINS)
            if physical.is_file():
                axes = safe_path(root,AXIS_RESULT)
                reply['spatial_origins'] = spatial_origins(root,ref,W.read(physical),
                                                         W.read(axes) if axes.is_file() else None)
            angular = safe_path(root,ANGULAR_RESULT)
            if angular.is_file():
                reply['spatial_angular'] = angular_summary(root,ref,W.read(angular))
                score = safe_path(root,ANGULAR_SCORE)
                if score.is_file():
                    reply['spatial_angular']['validation'] = angular_validation(root,W.read(angular),W.read(score))
                    linked = safe_path(root,MIXED_WINDOWS)
                    if linked.is_file():
                        reply['spatial_mixed'] = mixed_summary(root,W.read(score),W.read(linked))
                        projection = safe_path(root,MIXED_PREDICTION)
                        if projection.is_file():
                            reply['spatial_mixed']['prediction'] = mixed_projection(root,W.read(linked),W.read(projection))
    except (OSError,KeyError,ValueError,TypeError,ControlError):
        reply['spatial_error'] = 'Could not reopen the linked spatial response calibration.'
    try:
        path = safe_path(root,EXTENSIONS)
        if path.is_file():
            reply['extensions'] = open_readouts(root,W.read(path))
    except (OSError,KeyError,ValueError,TypeError,ControlError):
        reply['extensions_error'] = 'Could not match the extra samples to their saved open recordings.'
    return reply


def attachment(root,key):
    control.directory(root,key)
    return safe_path(root,control.OUTPUTS+'/'+key+'/validation.json')


def range_outcome(row):
    """Separate coverage of a smaller distance set from simple retention of the full domain."""
    if 'activity' in row:
        return row['activity']['status']
    if row['group']!='on_support':
        return row['group']
    if row.get('failure') or row.get('prediction') in ('open_observation','outside_support'):
        return 'unavailable'
    if 'continuous' in row:
        return 'point_only' if row['point']=='position' else 'unavailable'
    if row.get('distance_retained') is False:
        return 'missed'
    if row.get('distance_retained') is None or row.get('full_range') is None:
        return 'undecided'
    return 'full_range' if row['full_range'] else 'narrowed'


def signal_clocks(source,result):
    clocks = set(source['exposures'])
    if 'blank_sha256' not in source:
        return clocks
    region = result['region']
    signal = set(region['signal_exposures'])
    W.require(clocks==signal.union(region['blank']['exposures']),
              'Keep the shared blank separate from signal clocks.')
    return signal


def exposure_report(root,sealed,scores):
    """Read a frozen roster including cases without a linked result. Never call the estimator."""
    data,report = W.read(sealed),W.read(scores)
    W.require(report['sealed_sha256']==W.sha(sealed),'Use the saved scores for this sealed roster.')
    groups = {}
    for source,row in zip(data['cases'],report['rows'],strict=True):
        W.require(source['id']==row['id'],'Keep the original case order and every missing outcome.')
        result = None
        if 'blank_sha256' in source:
            saved = control.results(root,source['observation'])
            W.require(saved['receipt']['result_sha256']==source['result_sha256'],'Use the original matched observation.')
            result = saved['result']
        key = frozenset(signal_clocks(source,result))
        group = groups.setdefault(key,dict(cases=[],shared=False))
        group['cases'].append(dict(id=row['id'],outcome=range_outcome(row),point=row['point'],
                                   position_retained=row.get('position_retained'),failure=row.get('failure')))
        group['shared'] |= bool(source['shared'] or source['reused_result'])
    counts,unshared = Counter(),Counter()
    for group in groups.values():
        labels = {item['outcome'] for item in group['cases']}
        outcome = next(iter(labels)) if len(labels)==1 else 'disagreement'
        group['outcome'] = outcome
        counts[outcome] += 1
        if not group['shared']:
            unshared[outcome] += 1
    return dict(sealed_sha256=report['sealed_sha256'],scores_sha256=W.sha(scores),
                analyses=len(report['rows']),signal_sets=len(groups),all_sets=counts,unshared_sets=unshared,
                groups=list(groups.values()))


def comparisons(root):
    """Describe sealed results by physical signal exposure, without pooling methods."""
    groups,unavailable = {},[]
    for item in reversed(control.options(root)['saved']):
        key = item['id']
        try:
            path = attachment(root,key)
            if not path.is_file():
                continue
            saved = control.results(root,key)
            linked = summary(root,saved['receipt'],W.read(path),include_clocks=True)
            row = linked['case']
            clocks = set(linked['exposures'])
            signal = signal_clocks(linked,saved['result'])
            W.require(signal,'A scored measurement requires signal exposures.')
            observation = dict(id=key,method=item['method'],case=row['id'],point=row['point'],
                               shared=bool(row['shared'] or row['reused_result']),range_outcome=range_outcome(row),
                               **{k:row.get(k) for k in ('distance_mm','side','group','error_mm','wrong_side',
                                   'position_retained','distance_retained','full_range','radial_width_mm')})
            decision = row.get('decision')
            observation['status'] = (row.get('prediction') or row.get('continuous')
                                     or (decision or {}).get('status',row['point']))
            if 'activity' in row:
                info = row['activity']
                observation.update(status=info['status'],activity={k:info.get(k) for k in
                                   ('co_Bq','cs_Bq','source_mm','errors_Bq','truth_supported')})
            if 'stream' in linked:
                observation['related'] = 'open_with_prefix'
            elif 'continuous' in linked:
                observation['related'] = linked['continuous']['status']
            cohort = groups.setdefault(frozenset(signal),dict(all_clocks=set(),rows=[]))
            cohort['all_clocks'].update(clocks)
            cohort['rows'].append(observation)
        except (OSError,KeyError,ValueError,TypeError,ControlError):
            unavailable.append(key)
    uses = Counter(clock for cohort in groups.values() for clock in cohort['all_clocks'])
    return dict(groups=[dict(rows=g['rows'],overlap=any(uses[c]>1 for c in g['all_clocks']))
                        for g in groups.values()],unavailable=unavailable)


def summary(root,receipt,links,*,include_clocks=False):
    def load(ref):
        path = safe_path(root,ref['ref'])
        W.require(ref['ref'].startswith('.local/') and W.sha(path)==ref['sha256'],
                  'The linked validation evidence changed.')
        return W.read(path)
    sealed,scores = load(links['sealed']),load(links['scores'])
    case = links['case']
    source = {r['id']:r for r in sealed['cases']}[case]
    row = {r['id']:r for r in scores['rows']}[case]
    W.require(scores['sealed_sha256']==links['sealed']['sha256'] and
              source['observation']==receipt['id'] and source['result_sha256']==receipt['result_sha256'],
              'Match the sealed estimate and scored case to this observation.')
    result = dict(case=row,scores_sha256=links['scores']['sha256'])
    if include_clocks:
        result['exposures'] = source['exposures']
        if 'blank_sha256' in source:
            result['blank_sha256'] = source['blank_sha256']
    if receipt.get('method')=='mixed':
        W.require(scores['kind']=='gegi_observation_holdout_v1_activities' and 'activity_status' in source
                  and row['activity']['alternatives']==source['solutions']
                  and not any(k in links for k in ('prefix','measurement','continuous')),
                  'Link only the matching post-fit activity comparison.')
        return result
    if receipt.get('method') in ('stream','prediction','spatial'):
        key = 'continuous' if receipt['method']=='stream' else 'prediction'
        W.require(row[key]==source[key] and row['views']==source['views']
                  and not any(k in links for k in ('prefix','measurement','continuous')),
                  'Use the matching full-clock validation without an isolated comparison.')
        return result
    if 'continuous' in links:
        fit,measurement = load(links['continuous']),load(links['measurement'])
        recording = load(fit['recording'])
        schedule = load(recording['schedule'])
        declaration = load(schedule['declaration'])
        W.require(row['point']=='interval_only' and fit['kind']=='gegi_stream_mark_range_v1'
                  and declaration['transport']==measurement['transport']
                  and declaration['calibration']==fit['calibration'] and fit['source_mm']==row['source_mm']
                  and all(recording['native'][k]==measurement[k+'_native'] for k in ('co','ba')),
                  'Link the same three mixed exposures to the sealed isolated intervals.')
        choices = [dict(side=v['side'],distance_mm=v['distance_mm'],status=v['status'],**error)
                   for v,error in zip(fit['best'],fit['errors'],strict=True) if error is not None]
        result['continuous'] = dict(status=fit['status'],choices=choices,
              counts=[v['count'] for v in fit['views']],committed=[v['committed'] for v in fit['views']],
              result_sha256=links['continuous']['sha256'])
    if 'prefix' in links:
        prefix = load(links['prefix'])
        declaration = load(prefix['declaration'])
        full,measurement = load(declaration['full']),load(links['measurement'])
        recording = load(full['recording'])
        schedule = load(recording['schedule'])
        W.require(prefix['status']=='conditional_open_prefix' and full['status']=='open_observation'
                  and declaration['recording']==full['recording']
                  and load(schedule['declaration'])['transport']==measurement['transport']
                  and all(recording['native'][k]==measurement[k+'_native'] for k in ('co','ba'))
                  and prefix['estimate']['views']==full['views'] and row['group']=='on_support',
                  'Link continuous results from the same exposure and current stores.')
        choices = []
        for fit in prefix['estimate']['best']:
            if 'source_mm' in fit:
                choices.append(dict(side=fit['side'],distance_mm=fit['distance_mm'],status=fit['status'],
                                    error_mm=fit['distance_mm']-row['distance_mm'],
                                    position_error_mm=math.dist(fit['source_mm'],row['source_mm'])))
        result['stream'] = dict(choices=choices,status=prefix['estimate']['status'],
                                counts=[v['count'] for v in full['views']],
                                committed=[v['committed'] for v in full['views']],
                                missing_status=sorted({m['status'] for v in full['views'] for m in v['missing']}),
                                horizons=declaration['horizons'],prefix_sha256=links['prefix']['sha256'])
    if 'continuous' in links or 'prefix' in links:
        result['open_views'] = {k:v['record'] for k,v in recording['recordings'].items() if v['count'] is None}
    return result


def reopen(root,key):
    reply = control.results(root,key)
    try:
        path = attachment(root,key)
        if path.is_file():
            reply['validation'] = summary(root,reply['receipt'],W.read(path))
    except (OSError,KeyError,ValueError,TypeError,ControlError):
        reply['validation_error'] = 'The saved estimate is intact. Its separate validation files are missing or inconsistent.'
    views = reply.get('validation',{}).pop('open_views',{})
    if views:
        try:
            path = safe_path(root,EXTENSIONS)
            if path.is_file():
                reply['extensions'] = [r for r in open_readouts(root,W.read(path))
                                       if views.get(r['key'])==r['record']]
        except (OSError,KeyError,ValueError,TypeError,ControlError):
            reply['extensions_error'] = 'Could not reopen the extra samples for this observation.'
    return reply


def link(sealed,scores,case,measurement=None,prefix=None,continuous=None):
    def ref(path):
        return dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    items = [r for r in W.read(sealed)['cases'] if r['id']==case]
    W.require(len(items)==1 and items[0]['observation'],'Select one scored case with a saved observation.')
    key = items[0]['observation']
    receipt = control.results(W.ROOT,key)['receipt']
    links = dict(sealed=ref(sealed),scores=ref(scores),case=case)
    W.require(bool(measurement)==bool(prefix or continuous) and not (prefix and continuous),
              'Supply the isolated measurement with one matching continuous result.')
    if measurement:
        from gegi_observation_export import export
        observed = control.directory(W.ROOT,key)/'observation.json'
        W.require(export(measurement)==W.read(observed),'Link the original isolated measurement only.')
        links['measurement'] = ref(measurement)
        links['prefix' if prefix else 'continuous'] = ref(prefix or continuous)
    summary(W.ROOT,receipt,links)
    control.preserve(attachment(W.ROOT,key),links)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sealed','scores','measurement','prefix','continuous','extensions','parallax'):
        parser.add_argument('--'+name,type=Path)
    parser.add_argument('--case')
    parser.add_argument('--transfer',type=Path)
    parser.add_argument('--origins',type=Path)
    parser.add_argument('--axes',type=Path)
    parser.add_argument('--angular',type=Path)
    parser.add_argument('--angular-score',type=Path)
    parser.add_argument('--mixed-windows',type=Path)
    parser.add_argument('--mixed-response',type=Path)
    parser.add_argument('--mixed-prediction',type=Path)
    args = vars(parser.parse_args())
    positions = args.pop('mixed_windows')
    forward = args.pop('mixed_response')
    projection = args.pop('mixed_prediction')
    if projection and not positions:
        parser.error('--mixed-prediction needs the matching --mixed-windows.')
    if (positions or forward) and not (positions and forward and args['angular_score']):
        parser.error('Supply --mixed-windows and --mixed-response with the matching --angular-score.')
    angular = args.pop('angular')
    angular_score = args.pop('angular_score')
    if angular_score and not angular:
        parser.error('--angular-score needs the matching --angular result.')
    axes = args.pop('axes')
    if axes and not args['origins']:
        parser.error('--axes needs the matching --origins.')
    transfer = args.pop('transfer')
    origins = args.pop('origins')
    if (transfer or origins or angular) and not args['parallax']:
        parser.error('A spatial comparison needs the matching --parallax.')
    extensions = args.pop('extensions')
    parallax = args.pop('parallax')
    if parallax and not extensions and not any(args.values()):
        link_spatial(parallax,transfer,origins,axes,angular,angular_score,positions,forward,projection)
    elif extensions and not parallax and not any(args.values()):
        link_extensions(extensions)
    elif not extensions and not parallax and args['sealed'] and args['scores'] and not any(
            args[k] for k in ('case','measurement','prefix','continuous')):
        import json
        print(json.dumps(exposure_report(W.ROOT,args['sealed'],args['scores']),indent=2))
    elif not extensions and not parallax and all(args[k] for k in ('sealed','scores','case')):
        link(**args)
    else:
        parser.error('Use --parallax or --extensions alone, or --sealed, --scores and --case with validation evidence.')
