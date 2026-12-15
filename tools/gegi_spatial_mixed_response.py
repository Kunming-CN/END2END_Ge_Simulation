"""Forward prediction for the settled portion of a measured continuous three-pose recording."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_spatial_stream_control as spatial
from gegi_observation_control import W,asset,preserve
from gegi_observed_stream_range import NAMES,bind,read

KIND = 'gegi_spatial_mixed_response_v1'


def linked(timeline):
    """Resolve the original model rather than choosing a second geometry or arrival law."""
    index = W.read(asset(W.ROOT,timeline))
    ref = read(index['declaration'])['transfer']
    transfer = W.read(asset(W.ROOT,ref))
    source = read(transfer['declaration'])['paired']
    paired = W.read(asset(W.ROOT,source))
    activity = read(read(paired['declaration'])['activity'])
    prediction = read(activity['declaration'])['prediction']
    files = dict(timeline=timeline,transfer=ref,paired=source,prediction=prediction,
                 calibration=read(prediction)['calibration'])
    template = spatial.template(files)
    W.require(index['kind']=='gegi_spatial_clock_patterns_v1' and transfer['labels']==index['labels']==template['labels']
              and index['live_ns']==template['live_time_ns'] and index['exposure_ns']==template['exposure_ns'],
              'Use the linked continuous observation clock and pattern labels.')
    template.update(kind=KIND+'_input',timeline_sha256=timeline['sha256'],
                    sample_period_ns=index['sample_period_ns'],phase_ns=0,context_limit=index['context_limit'],
                    co_Bq=transfer['rates_per_s'][0],ba_initial_per_s=transfer['rates_per_s'][1])
    return files,template


def clean_hits(hits,label,segments):
    """Keep measured geometric alternatives only. A missing list is different from a measured empty set."""
    W.require(isinstance(hits,list),'Supply a list of measured cone intersections.')
    result = []
    seen = set()
    for hit in hits:
        W.require(isinstance(hit,dict) and hit.get('side') in ('left','right') and
                  all(type(hit.get(k)) is int and hit[k]>=0 for k in ('mode_index','order_index')),
                  'Keep the measured mode, ordering and ray for each intersection.')
        key = hit['side'],hit['mode_index'],hit['order_index']
        W.require(key not in seen and ('interval_mm' in hit)!=('roots_mm' in hit),
                  'Keep both roots of a cone on one ray together.')
        seen.add(key)
        field = 'interval_mm' if 'interval_mm' in hit else 'roots_mm'
        xs = hit[field]
        limits = segments[hit['side']]['radius_mm']
        W.require(isinstance(xs,list) and 1<=len(xs)<=2
                  and all(type(x) in (int,float) and limits[0]<=x<=limits[1] for x in xs)
                  and xs==sorted(xs) and (field!='interval_mm' or xs==limits),
                  'Keep ordered world radii in mm within the installed segment.')
        result.append(dict(side=key[0],mode_index=key[1],order_index=key[2],**{field:xs}))
    sides = {'left','right'} if label=='both' else {label} if label in ('left','right') else set()
    W.require({h['side'] for h in result}==sides,'Keep all measured sides of the original trigger.')
    return result


def fit_template(template):
    return dict({k:v for k,v in template.items() if k not in ('co_Bq','ba_initial_per_s','cs_equilibrium_Bq')},
                fit_activities=True)


def clean(raw,template,files=None,*,segments=None):
    W.require(isinstance(raw,dict),'Provide a mixed-source measurement.')
    expected = dict(template)
    del expected['ba_initial_per_s']
    if 'fit_activities' in raw:
        W.require(raw['fit_activities'] is True and not {'co_Bq','cs_equilibrium_Bq','ba_initial_per_s'}&raw.keys(),
                  'For a joint fit, omit all supplied source rates.')
        expected = fit_template(template)
    else:
        W.require(('ba_initial_per_s' in raw)!=('cs_equilibrium_Bq' in raw),
                  'Supply either the initial Ba rate or the Cs activity in secular equilibrium.')
        key = 'cs_equilibrium_Bq' if 'cs_equilibrium_Bq' in raw else 'ba_initial_per_s'
        W.require(all(type(raw.get(k)) in (float,int) and 0<=raw[k]<math.inf for k in ('co_Bq',key)),
                  'Give nonnegative finite rates in decays/s.')
        expected.update(co_Bq=raw['co_Bq'])
        expected[key] = raw[key]
    data = spatial.clean(raw,expected)
    for j,name in enumerate(NAMES):
        cards = data['views'][name]['cards']
        for card,source in zip(cards,raw['views'][name]['cards'],strict=True):
            if 'intersections' in source:
                if segments is None:
                    W.require(files and files['prediction']['sha256']==expected['prediction_sha256'],
                              'Use the installed continuous prediction geometry.')
                    model = W.read(asset(W.ROOT,files['prediction']))
                    segments = W.read(asset(W.ROOT,model['segments']))['segments']
                card['intersections'] = clean_hits(source['intersections'],card['pattern'],segments[j])
    W.require(all(c['trigger_time_ns']%expected['sample_period_ns']==0 for v in data['views'].values()
                  for c in v['cards']),'Use the calibrated zero-phase ADC clock.')
    return data


def moments(base,mixed,w):
    """Full-record fluctuations and the effect of deleting one *paired* calibration schedule."""
    import numpy as np
    if w['mean'] is None:
        return dict(status=w['status']),None
    mean = np.zeros(5)
    second = np.zeros((5,5))
    leave = np.zeros_like(base,dtype=float)
    available = True
    for key,x in [('background_weights',base),('mixed_weights',mixed)]:
        coeff = np.asarray(w[key])
        mass = coeff.sum()
        if not mass:
            continue
        contribution = coeff@x
        mean += contribution
        second += (x.T*coeff)@x
        # The arrival probability of each stratum stays fixed. Only its conditional
        # training distribution changes when a paired schedule is removed.
        denominator = mass-coeff
        if np.any(denominator<=0):
            available = False
        else:
            leave += mass*(contribution-coeff[:,None]*x)/denominator[:,None]
    covariance = second-np.outer(mean,mean)
    return dict(status=w['status'],mean=mean.tolist(),record_covariance=covariance.tolist(),
                record_sd=np.sqrt(np.maximum(np.diag(covariance),0)).tolist(),
                background_effective_schedules=w['background_effective_schedules'],
                positive_effective_schedules=w['positive_effective_schedules']),leave if available else None


def radial_comparison(view,model,side,limits,step):
    """Compare two cumulative set counts on their exact common changes, including label-only bounds."""
    from collections import Counter
    from gegi_spatial_radial_response import steps
    counts = Counter()
    for ray,radius,kind in steps(view['radial'],math.ceil(view['stop_ns']/step)):
        if ray==side:
            counts[radius,kind] += 1
    total = view['patterns'][spatial.LABELS.index(side)]
    both = view['patterns'][spatial.LABELS.index('both')]
    unknown = dict(contained=total,intersects=total+both)
    for (_,kind),n in counts.items():
        unknown[kind] -= n
    knots = {v['radius_mm']:v for v in model}
    values = []
    current = dict(contained=0,intersects=0)
    predicted = dict(contained=0.,intersects=0.)
    for radius in sorted(set(limits)|set(knots)|{r for r,_ in counts}):
        predicted = knots.get(radius,predicted)
        row = dict(radius_mm=radius)
        for kind in current:
            current[kind] += counts[radius,kind]
            hi = current[kind]+unknown[kind]
            lo = hi if radius==limits[1] else current[kind]
            row[kind] = dict(observed=[lo,hi],expected=predicted[kind])
        values.append(row)
    return values


def bank_response(index,paired,rates,clock,key,stop,co,ba,view,geometry):
    import gegi_spatial_record_law as records
    import numpy as np
    import gegi_spatial_clock_patterns as times
    bank = paired['banks'][key]
    calibration_view = clock['views'][key]
    points = paired['points']
    history = index['banks'][key]
    def totals(uid):
        return times.counts(index['records'][uid]['entries'],stop)
    base = np.asarray([totals(r['background']) for r in history])
    mixed = np.asarray([[totals(uid) for uid in r['mixed']] for r in history])
    support = rates['banks'][key]['support']
    law = times.transfer.estimate(bank,calibration_view,points,support,co,ba)
    blank = times.transfer.estimate(bank,calibration_view,points,support,0.,ba)[points[0]]
    results,leave = [],[]
    for j,weights in enumerate([blank,*[law[k] for k in points]]):
        signal = mixed[:,max(0,j-1)]
        item,deleted = moments(base,signal,weights)
        # Reuse the full-schedule arrival weights, checking the mean over the settled interval only.
        item['record_support'] = records.match(base,signal,dict(weights,mean=item.get('mean')),view['patterns'])
        if geometry and weights['mean'] is not None:
            import gegi_spatial_radial_response as response
            model,archive,segments = geometry
            point = points[j-1] if j else 'initial_ba'
            if stop==times.horizon(index['live_ns']) and [co if j else model['rates_per_s'][0],ba]==model['rates_per_s']:
                curves = model['banks'][key][point]
            else:
                curves = response.curves(archive['records'],history,max(0,j-1),weights,stop)
            item['radii'] = {side:radial_comparison(view,curve,side,segments[bank['pose']][side]['radius_mm'],
                                                   index['sample_period_ns']) for side,curve in curves.items()}
        results.append(item)
        leave.append(deleted)
    covariance = None
    if all(x is not None for x in leave):
        a = np.column_stack(leave)
        a -= a.mean(axis=0)
        cov = ((len(a)-1)/len(a))*(a.T@a)
        covariance = cov.tolist()
        for item,sd in zip(results,np.sqrt(np.diag(cov)).reshape(len(results),5),strict=True):
            item['calibration_se'] = sd.tolist()
    return dict(key=key,pose=bank['pose'],schedules=len(history),predictions=results,
                calibration_covariance=covariance)


def common_response(files,index,rates,paired,data,banks,views,clock=None):
    """Compare complete training schedules at each measured stopping time."""
    import gegi_cs_family_timeline as joint
    import numpy as np
    model = read(files['cs_common'])
    W.require(model['kind']==joint.KIND and model['producer']==bind(Path(joint.__file__))
              and model['timeline']==files['timeline'] and model['delays']==files['cs_delays']
              and [model['co_Bq'],model['ba_initial_per_s']]==rates['rates_per_s'],
              'Use matching Cs, Co and initial Ba reference times and rates.')
    co,cs = data['co_Bq'],data['cs_equilibrium_Bq']
    nominal = (cs==model['cs_Bq'] and data['ba_initial_per_s']==model['ba_initial_per_s']
               and co in (0,model['co_Bq']))
    out = dict(cs_Bq=model['cs_Bq'],co_Bq=model['co_Bq'],counts=model['counts'],banks=[])
    library = None
    if 'cs_activity' in files:
        import gegi_cs_activity_transfer as activity
        library = read(files['cs_activity'])
        W.require(library['kind']==activity.KIND and library['producer']==bind(Path(activity.__file__))
                  and library['common']==files['cs_common'] and library['paired']==files['paired']
                  and library['transfer']==files['transfer'],'Match the paired Cs activity support.')
        out.update(support=activity.section(library,cs),cs_Bq=cs,co_Bq=co)
        if clock is None:
            clock = read(paired['clock'])
    elif not nominal:
        return dict(out,status='different_rates')
    points = paired['points']
    for item in banks:
        key,pose = item['key'],item['pose']
        stop = math.ceil(views[pose]['stop_ns']/index['sample_period_ns'])
        hist = index['banks'][key]
        def vectors(changed):
            def totals(uid):
                record = index['records'][uid]
                if changed:
                    record = model['updated'].get(uid,record)
                return joint.times.counts(record['entries'],stop)
            return np.array([[totals(uid) for uid in [r['background'],*r['mixed']]] for r in hist])
        values = vectors(True)
        if library:
            weights = activity.weights(library['banks'][key],paired['banks'][key],clock['views'][key],points,co,cs)
            differences = values-vectors(False)
        else:
            stored = rates['banks'][key]
            weights = [stored['background'][points[0]]]+[stored['nominal'][p] for p in points if co]
        rows = []
        for j,w in enumerate(weights):
            row = dict(point=points[j-1] if j else None,mean=None,delta=None,record_sd=None,
                       no_unknown=w['no_unknown_probability']*(1. if library else model['no_unknown'][pose]))
            rows.append(row)
            if library:
                row.update(status=w['status'],background_effective_schedules=w.get('background_effective_schedules'),
                           positive_effective_schedules=w.get('positive_effective_schedules'))
                if not w['supported'] or w['mean'] is None:
                    continue
            value,_ = moments(values[:,0],values[:,j],w)
            if library:
                # Compare each trace to its own control under exactly the same schedule weights.
                delta = (np.asarray(w['background_weights'])@differences[:,0]+
                         np.asarray(w['mixed_weights'])@differences[:,j]).tolist()
            else:
                delta = [a-b for a,b in zip(value['mean'],item['predictions'][j]['mean'],strict=True)]
            row.update(mean=value['mean'],delta=delta,record_sd=value['record_sd'])
        out['banks'].append(dict(key=key,pose=pose,predictions=rows))
    return dict(out,status='reference_rates' if nominal else 'transferred_rates')


def compare_prefix(model,data,views,paired):
    """A simultaneous reference check only at the two calibrated input strengths."""
    from gegi_spatial_prefix_calibration import maximum
    report = dict(status='different_rates',rank=model['rank'],groups=len(model['scores']),
                  reference_rates=model['rates_per_s'],threshold=model['threshold'])
    if model['rates_per_s']!=[data['co_Bq'],data['ba_initial_per_s']]:
        return report
    rows = []
    step = data['sample_period_ns']
    for j,(name,view) in enumerate(zip(NAMES,views,strict=True)):
        if view['stop_ns']<=0:
            continue
        entries = [(round(c['trigger_time_ns']/step),c['id'],model['labels'].index(c['pattern']))
                   for c in data['views'][name]['cards']]
        stop = math.ceil(view['stop_ns']/step)
        for key,bank in model['curves'].items():
            if paired['banks'][key]['pose']!=j:
                continue
            for point,curve in bank.items():
                r = maximum(curve,entries,stop)
                rows.append(dict(r,pose=j,bank=key,point=point,within=r['value']<=model['threshold']))
    return dict(report,status='compared' if rows else 'no_settled_support',rows=rows)


def equilibrium_budget(clock,template,activity):
    """Only the initial population feeds this calibration. New families remain separate."""
    import gegi_cs_inventory_clock as inventory
    study = read(clock['inventory'])
    inputs = read(study['schedule'])
    law = next(iter(inputs['views'].values()))['start']['contract']
    params = law['parameters']
    W.require(law['policy']=='secular_equilibrium_poisson_daughters_v1'
              and law['initial_mean_decay_rate_per_s']==template['ba_initial_per_s']
              and law['cs137_activity_Bq']*params['feeding_probability']==law['initial_mean_decay_rate_per_s']
              and study['cesium_world_mm']==template['initial_ba_mm']
              and inputs['exposure_ns']==template['exposure_ns'] and inputs['live_time_ns']==template['live_time_ns']
              and all(v['background']['decay_per_ns']==params['lambda_per_ns'] for v in clock['views'].values()),
              'Use the calibrated initial inventory, source position and lifetime.')
    budget = inventory.decay_budget(activity,params['feeding_probability'],params['mean_lifetime_ns'],
                                    inputs['exposure_ns'],inputs['live_time_ns'])
    return dict(budget,parameters_sha256=law['parameters_sha256'],producer=bind(Path(inventory.__file__)),
                scope='Nuclear clock only. The separate common readout includes new Cs currents when available.')


def settled_views(data):
    import gegi_spatial_clock_patterns as times
    views = []
    for name in NAMES:
        v = data['views'][name]
        watermark = min(v['missing'],default=None)
        stop = times.horizon(data['live_time_ns'],watermark)
        settled = [0]*len(data['labels'])
        pending,radial,missing_geometry = [],[],[]
        for card in v['cards']:
            if card['trigger_time_ns']<stop*times.DT:
                settled[data['labels'].index(card['pattern'])] += 1
                if card.get('intersections'):
                    radial.append(dict(card,tick=round(card['trigger_time_ns']/times.DT)))
                elif card['pattern'] in ('left','right','both'):
                    missing_geometry.append(card['id'])
            else:
                pending.append(card['id'])
        views.append(dict(status=v['status'],committed=len(v['cards']),patterns=settled,pending_ids=pending,
                          stop_ns=min(stop*times.DT,data['live_time_ns']),watermark_ns=watermark,
                          radial=radial,missing_radial_ids=missing_geometry))
    return views


def fit_report(files,path,views,data,paired,result):
    return dict(kind=KIND,observation_sha256=W.sha(path),producer=bind(Path(__file__)),**files,views=views,
                activity_fit=result,labels=data['labels'],positions_mm=paired['positions_mm'],
                scope='Local conditional fits on the supported training histories. No source selection, '
                      'calibrated interval or classification threshold.')


def infer(files,path):
    if set(files)=={'cs_activity'}:
        import gegi_cs_activity_model as portable
        return portable.infer(files,path)
    import gegi_spatial_record_law as records
    import gegi_spatial_clock_patterns as times
    actual,template = linked(files['timeline'])
    calibration = None
    if 'prefix' in files:
        import gegi_spatial_prefix_calibration as prefix
        calibration = read(files['prefix'])
        W.require(calibration['kind']==prefix.KIND and calibration['timeline']==files['timeline']
                  and calibration['producer']==bind(Path(prefix.__file__)) and calibration['labels']==template['labels'],
                  'Keep the simultaneous clock calibration attached to its original timelines.')
        actual['prefix'] = files['prefix']
    background = None
    if 'ba_clock' in files:
        import gegi_spatial_background_clock as ba_clock
        background = read(files['ba_clock'])
        W.require(background['kind']==ba_clock.KIND and background['producer']==bind(Path(ba_clock.__file__))
                  and background['mixed']==actual.get('prefix') and background['timeline']==files['timeline']
                  and background['rates_per_s']==[0.,template['ba_initial_per_s']],
                  'Use the pure Ba reference on its original paired schedules.')
        actual['ba_clock'] = files['ba_clock']
    geometry = None
    if 'radial_response' in files:
        import gegi_spatial_radial_response as response
        model = read(files['radial_response'])
        archive = read(model['radial'])
        W.require(model['kind']==response.KIND and model['producer']==bind(Path(response.__file__))
                  and archive['producer']==bind(Path(response.radial.__file__)) and archive['timeline']==files['timeline']
                  and archive['segments']==read(files['prediction'])['segments'],'Use the matching measured radii.')
        geometry = model,archive,read(archive['segments'])['segments']
        actual['radial_response'] = files['radial_response']
    if 'cs_delays' in files:
        actual['cs_delays'] = files['cs_delays']
        if 'cs_common' in files:
            actual['cs_common'] = files['cs_common']
            if 'cs_activity' in files:
                actual['cs_activity'] = files['cs_activity']
    W.require(actual==files,'Preserve the linked background, training clocks and angular model.')
    data = clean(W.read(path),template,files)
    index,rates,paired = [read(files[k]) for k in ('timeline','transfer','paired')]
    W.require(index['producer']==bind(Path(times.__file__)) and index['context_limit']==times.LIMIT
              and index['sample_period_ns']==times.DT and rates['producer']==bind(Path(times.transfer.__file__)),
              'Use the original ADC clock and conditional transfer.')
    clock = read(paired['clock'])
    extra = {}
    if 'cs_equilibrium_Bq' in data:
        extra['cs_clock'] = equilibrium_budget(clock,template,data['cs_equilibrium_Bq'])
        data['ba_initial_per_s'] = extra['cs_clock']['initial_rate_per_s']
        if 'cs_delays' in files:
            import gegi_cs_delay_response as delays
            model = read(files['cs_delays'])
            W.require(model['kind']==delays.KIND and model['inventory']==clock['inventory']
                      and model['producer']==bind(Path(delays.__file__)) and model['live_ns']==template['live_time_ns']
                      and model['exposure_ns']==template['exposure_ns'],'Keep the original Cs delay calibration.')
            cs = data['cs_equilibrium_Bq']
            extra['new_family_deposits'] = model['reference'] if cs==model['reference_Bq'] else delays.project(model,cs)
    views = settled_views(data)
    if data.get('fit_activities'):
        import gegi_cs_activity_fit as fit
        W.require('cs_activity' in files,'Install the common equilibrium activity response.')
        result = fit.fit(files,index,paired,clock,views)
        return fit_report(files,path,views,data,paired,result)
    banks = []
    for i,view in enumerate(views):
        stop = times.horizon(data['live_time_ns'],view['watermark_ns'])
        if stop:
            for key,bank in paired['banks'].items():
                if bank['pose']==i:
                    banks.append(bank_response(index,paired,rates,clock,key,stop,data['co_Bq'],
                                               data['ba_initial_per_s'],view,geometry))
    if 'cs_common' in files:
        extra['cs_readout'] = common_response(files,index,rates,paired,data,banks,views,clock)
    check = compare_prefix(calibration,data,views,paired) if calibration else None
    # Hold the initial inventory fixed. The separate background hypothesis always sets Co to zero.
    blank = compare_prefix(background,dict(data,co_Bq=0.),views,paired) if background else None
    return dict(kind=KIND,observation_sha256=W.sha(path),producer=bind(Path(__file__)),**files,views=views,
                record_law=bind(Path(records.__file__)),prefix_check=check,ba_clock_check=blank,**extra,
                sample_period_ns=data['sample_period_ns'],
                labels=data['labels'],co_Bq=data['co_Bq'],ba_initial_per_s=data['ba_initial_per_s'],banks=banks,
                points=['initial_ba',*paired['points']],positions_mm=paired['positions_mm'],
                scope='Conditional forward response at supplied rates. Open views only use settled pivots. '
                      'No source selection, distance interval or experimental validation.')


def export(timeline,positions,co=None,ba=None,*,cs=None,fit=False):
    files,template = linked(timeline)
    data = spatial.export(files,positions,include_intersections=True)
    inputs = read(read(read(positions)['declaration'])['samples'])
    W.require(inputs['sample_period_ns']==template['sample_period_ns']
              and all(v['phase_ns']==template['phase_ns'] for v in inputs['views'].values()),
              'Keep the original zero phase and ADC period.')
    if fit:
        W.require(co is None and ba is None and cs is None,'Omit all rates for a joint fit.')
        raw = dict(fit_template(template),views=data['views'])
        return clean(raw,template,files)
    W.require((cs is None)!=(ba is None),'Select one source activity for the initial inventory.')
    raw = dict(template,views=data['views'],co_Bq=co,ba_initial_per_s=ba)
    if cs is not None:
        del raw['ba_initial_per_s']
        raw['cs_equilibrium_Bq'] = cs
    return clean(raw,template,files)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeline',type=Path,required=True)
    parser.add_argument('--positions',type=Path,required=True)
    parser.add_argument('--co-Bq',dest='co',type=float)
    rate = parser.add_mutually_exclusive_group(required=True)
    rate.add_argument('--fit-activities',action='store_true',help='Fit both rates under secular equilibrium')
    rate.add_argument('--ba-initial-per-s',dest='ba',type=float)
    rate.add_argument('--cs-equilibrium-Bq',dest='cs',type=float,help='Cs activity supplying the initial Ba inventory')
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    path = args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not path.exists(),'Use a fresh local export path.')
    preserve(path,export(bind(args.timeline),bind(args.positions),args.co,args.ba,cs=args.cs,fit=args.fit_activities))
