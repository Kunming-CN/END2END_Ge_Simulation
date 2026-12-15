"""Compare sealed three-pose estimates with a separate list of source positions."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import gegi_observation_control as control
from scenario_workflow import ROOT, read, require, sha

KIND = 'gegi_observation_holdout_v1'


def seal(roster,root=ROOT):
    """Capture the whole declared roster without reading truth or invoking any fit."""
    cases = read(roster)
    require(type(cases) is list and cases,'Supply an ordered list of original acquisitions.')
    rows,seen,version = [],set(),None
    for case in cases:
        name,clocks,key = case['id'],case['exposures'],case['observation']
        require(type(name) is str and name and name not in seen and
                type(clocks) is list and clocks and all(type(x) is str and x for x in clocks)
                and len(set(clocks))==len(clocks),'Use distinct case IDs and actual exposure identities.')
        seen.add(name)
        row = dict(id=name,exposures=clocks,observation=key)
        if key is None:
            require(type(case.get('failure')) is str and case['failure'],'Preserve the missing result reason.')
            row.update(failure=case['failure'])
        else:
            reply = control.results(root,key)
            fit,receipt = reply['result'],reply['receipt']
            if receipt.get('method')=='mixed':
                measured = fit.get('activity_fit')
                require(measured and measured['kind']=='gegi_cs_activity_fit_v1'
                        and receipt['observed']==[v['committed'] for v in fit['views']],
                        'Score only anonymous activity fits. Supplied-rate predictions have no fitted activities.')
                hashes = dict(activity=fit['cs_activity']['sha256'],estimator=measured['producer']['sha256'],
                              response=fit['cs_common']['sha256'],continuous=fit['producer']['sha256'])
                row.update(activity_status=measured['status'],support=fit['cs_activity'],positions_mm=fit['positions_mm'],
                           views=[{k:v[k] for k in ('status','stop_ns','committed')} for v in fit['views']],
                           solutions=[{k:v for k,v in s.items() if k!='banks'} for s in measured['solutions']])
            elif receipt.get('method') in ('prediction','spatial'):
                expected = ('gegi_spatial_stream_prediction_v1_control' if receipt['method']=='spatial'
                            else 'gegi_stream_prediction_region_v1')
                views = fit['views']
                opened = any(v['count'] is None for v in views)
                require(fit['kind']==expected and len(views)==3
                        and receipt['observed']==[v['committed'] for v in views]
                        and opened==(fit['status']=='open_observation') and opened==('regions' not in fit),
                        'Preserve the predictive intervals and all three continuous clocks.')
                hashes = dict(calibration=fit['calibration']['sha256'],prediction=fit['prediction']['sha256'],
                              estimator=fit['producer']['sha256'])
                row.update(interval_only=True,prediction=fit['status'],views=views,
                           decision=fit['status'],regions=fit.get('regions'),background='not_applied')
            elif receipt.get('method')=='stream':
                views = fit['views']
                opened = any(v['count'] is None for v in views)
                require(fit['kind']=='gegi_observed_stream_range_v1' and len(views)==3
                        and receipt['observed']==[v['committed'] for v in views]
                        and opened==(fit['status']=='open_observation') and not (opened and fit['best']),
                        'Keep all three continuous records and every open view.')
                hashes = dict(calibration=fit['calibration']['sha256'],estimator=fit['solver']['sha256'],
                              continuous=fit['producer']['sha256'])
                row.update(continuous=fit['status'],views=views,best=fit['best'],background='not_applied')
            elif receipt.get('method') in ('cascade','matched'):
                region = fit['region']
                matched = receipt['method']=='matched'
                kind = 'gegi_matched_background_v1_region' if matched else 'gegi_direct_pair_response_v1_region'
                require(region['kind']==kind and fit['decision']==region['decision'],
                        'Keep the measured cascade region and its decision together.')
                hashes = dict(region=fit['region_sha256'],estimator=region['producer']['sha256'])
                if matched:
                    require(set(clocks)==set(region['signal_exposures']),'Use the original signal exposure IDs.')
                    row['exposures'] = clocks+region['blank']['exposures']
                    row['blank_sha256'] = fit['blank_sha256']
                views = region['observations']
                row.update(interval_only=True,observed=[sum(v['marks'].values()) for v in views],
                           unknown=[v['unknown'] for v in views],background='not_applied')
            else:
                hashes = {k:fit[k+'_sha256'] for k in ('calibration','region','reference')}
                hashes.update(estimator=fit['producer']['sha256'])
                point = fit['point']
                row.update(best=point['best'],observed=point['observed'],unknown=point['unknown'],
                           background=fit['background']['decision'])
            hashes.update(adapter=receipt['worker_sha256'])
            require(version is None or version==hashes,'Keep analysis and calibration versions separate.')
            version = hashes
            row.update(result_sha256=receipt['result_sha256'])
            if not {'continuous','prediction','activity_status'}.intersection(row):
                row.update(decision=fit['decision'],regions=fit['region']['regions'])
        rows.append(row)
    uses = Counter(x for r in rows for x in r['exposures'])
    results = Counter(r['observation'] for r in rows if r['observation'])
    for r in rows:
        r['shared'] = [x for x in r['exposures'] if uses[x]>1]
        r['reused_result'] = results[r['observation']]>1
    return dict(kind=KIND+'_sealed',roster_sha256=sha(roster),producer_sha256=sha(__file__),
                version_sha256=version,cases=rows)


def union(intervals):
    merged = []
    for lo,hi in sorted(intervals):
        if merged and lo<=merged[-1][1]:
            merged[-1][1] = max(hi,merged[-1][1])
        else:
            merged.append([lo,hi])
    return merged


def ranges(rows):
    kept,pending = [],[]
    for r in rows:
        if r['status']=='undecided':
            pending.append(r['segment_mm'])
        elif r['status']!='excluded':
            kept.append(r['distance_mm'])
    return union(kept),union(kept+pending)


def retained(bounds,distance):
    for value,intervals in zip((True,None),bounds,strict=True):
        if any(lo<=distance<=hi for lo,hi in intervals):
            return value
    return False


def evaluate(row,xyz):
    item = dict(id=row['id'],shared=row['shared'],reused_result=row['reused_result'],source_mm=xyz,
                background=row.get('background','unavailable'),
                failure=row.get('failure'),unknown=row.get('unknown'),decision=row.get('decision'))
    peaks = row.get('best',[])
    unique = len(peaks)==1 and 'source_mm' in peaks[0]
    item['point'] = ('interval_only' if row.get('interval_only') else
                     'unavailable' if row.get('failure') or not peaks else 'tie' if len(peaks)>1
                     else 'position' if unique else 'no_cobalt')
    if 'continuous' in row:
        item.update(continuous=row['continuous'],views=row['views'],
                    extrapolated=any(p['status']=='extrapolated' for p in peaks))
    if 'prediction' in row:
        item.update(prediction=row['prediction'],views=row['views'])
    if xyz is None:
        return dict(item,group='background')
    require(type(xyz) is list and len(xyz)==3 and all(type(x) in (int,float) and math.isfinite(x) for x in xyz),
            'Use configured Co coordinates in mm or null for the initial Ba only.')
    x,y,z = xyz
    if y!=0 or abs(x)!=z or not 40<=z<=80:
        return dict(item,group='off_support')
    side = 'left' if x<0 else 'right'
    distance = math.hypot(*xyz)
    item.update(group='on_support',side=side,distance_mm=distance)
    if row.get('failure'):
        return item
    if unique:
        best = peaks[0]
        item.update(wrong_side=best['side']!=side,error_mm=best['distance_mm']-distance,
                    position_error_mm=math.dist(xyz,best['source_mm']))
    if 'continuous' in row or row.get('prediction') in ('open_observation','outside_support','undecided'):
        return item
    regions = row['regions']
    radial = ranges(r for rows in regions.values() for r in rows)
    full = union(r['segment_mm'] for rows in regions.values() for r in rows)
    item.update(position_retained=retained(ranges(regions[side]),distance),
                distance_retained=retained(radial,distance),
                radial_width_mm=[math.fsum(hi-lo for lo,hi in part) for part in radial],
                full_range=True if radial[0]==full else None if radial[1]==full else False)
    return item


def summary(rows):
    on = [r for r in rows if r['group']=='on_support']
    bg = [r for r in rows if r['group']=='background']
    def contains(field):
        hits = sum(r.get(field) is True for r in on)
        misses = sum(r.get(field) is False for r in on)
        n = len(on)
        return dict(hits=hits,misses=misses,unknown=n-hits-misses,
                    fraction_bounds=[hits/n,(n-misses)/n] if n else None)
    errors = [r['error_mm'] for r in on if 'error_mm' in r]
    def mean(values):
        return math.fsum(values)/len(values) if values else None
    return dict(total=len(rows),on_support=len(on),off_support=len(rows)-len(on)-len(bg),
                missing=sum(bool(r['failure']) for r in rows),background_only=len(bg),
                background_tests=Counter(r['background'] for r in bg),
                background_point_positions=sum(r['point']=='position' for r in bg),
                signal_tests=Counter(r['background'] for r in on),
                points=Counter(r['point'] for r in on),unique_positions=len(errors),
                wrong_side=sum(r.get('wrong_side') is True for r in on),
                bias_mm=mean(errors),mean_absolute_error_mm=mean(list(map(abs,errors))),
                mean_position_error_mm=mean([r['position_error_mm'] for r in on if 'position_error_mm' in r]),
                position=contains('position_retained'),distance=contains('distance_retained'),
                full_range=contains('full_range'))


def continuous_summary(rows):
    """Distance residuals outside calibration stay separate from local estimates."""
    on = [r for r in rows if r['group']=='on_support']
    bg = [r for r in rows if r['group']=='background']
    def errors(status):
        points = [r for r in on if r.get('continuous')==status and 'error_mm' in r]
        def mean(values):
            return math.fsum(values)/len(points) if points else None
        return dict(n=len(points),wrong_side=sum(r['wrong_side'] for r in points),
                    bias_mm=mean(r['error_mm'] for r in points),
                    mean_absolute_error_mm=mean(abs(r['error_mm']) for r in points),
                    mean_position_error_mm=mean(r['position_error_mm'] for r in points))
    return dict(total=len(rows),on_support=len(on),off_support=len(rows)-len(on)-len(bg),
                background_only=len(bg),background_outcomes=Counter(r.get('continuous','missing') for r in bg),
                outcomes=Counter(r.get('continuous','missing') for r in rows),
                on_support_outcomes=Counter(r.get('continuous','missing') for r in on),
                local_fit=errors('local_fit'),extrapolated=errors('extrapolated'))


def evaluate_activity(row,truth,library):
    """Compare only the configured hypothesis, after freezing all alternatives."""
    require(isinstance(truth,dict) and 'source_mm' in truth and
            all(type(truth.get(k)) in (int,float) and 0<=truth[k]<math.inf
                for k in ('cs_equilibrium_Bq','co_Bq')),'Provide configured Cs and Co rates in Bq and the Co position.')
    cs,co,xyz = truth['cs_equilibrium_Bq'],truth['co_Bq'],truth['source_mm']
    require((co==0 and xyz is None) or (co>0 and isinstance(xyz,list) and len(xyz)==3
            and all(type(x) in (float,int) and math.isfinite(x) for x in xyz)),
            'Use a Co position in mm for positive activity and null when Co is absent.')
    info = dict(cs_Bq=cs,co_Bq=co,source_mm=xyz,errors_Bq=None,status='missing',alternatives=row.get('solutions',[]))
    item = dict(id=row['id'],group='activities',point='activity',shared=row['shared'],activity=info,
                reused_result=row['reused_result'],failure=row.get('failure'))
    if row.get('failure'):
        return item
    positions = row['positions_mm']
    point = next((k for k,v in positions.items() if v==xyz),None)
    info.update(point=point,views=row['views'],status=row['activity_status'])
    if co and point is None:
        info['status'] = 'unmodeled_position'
        return item
    inside = library['cs_Bq_support'][0]<=cs<=library['cs_Bq_support'][1]
    if co:
        for bank in library['banks'].values():
            cell = bank['cells'][point]
            mu = co/library['co_Bq']*cell['co_known']
            x = mu/-math.expm1(-mu) if mu else 1.
            y = cs/library['cs_Bq']*bank['pooled']['known']
            inside = inside and all(a*x+b*y+c<=0 for a,b,c in cell['hull'])
    info['truth_supported'] = inside
    estimate = next((s for s in row['solutions'] if s['point']==point),None)
    if estimate:
        info['status'] = estimate['status']
        if 'maximum' in estimate:
            info['errors_Bq'] = dict(cs=estimate['cs_Bq']-cs,co=estimate['co_Bq']-co)
    return item


def activity_summary(rows):
    return dict(total=len(rows),outcomes=Counter(r['activity']['status'] for r in rows),
                outside_support=sum(r['activity'].get('truth_supported') is False for r in rows),
                errors_available=sum(r['activity']['errors_Bq'] is not None for r in rows))


def score(sealed,truth):
    data = read(sealed)
    require(data['kind']==KIND+'_sealed' and data['producer_sha256']==sha(__file__),
            'Use the matching sealed cases and scorer.')
    labels = read(truth)
    require(type(labels) is dict and set(labels)=={r['id'] for r in data['cases']},
            'Provide one configured position or background designation for every sealed ID.')
    if 'activity' in (data['version_sha256'] or {}) or (not data['version_sha256'] and
            all(isinstance(x,dict) and 'cs_equilibrium_Bq' in x for x in labels.values())):
        link = next((r['support'] for r in data['cases'] if 'support' in r),None)
        library = read(control.asset(ROOT,link)) if link else None
        rows = [evaluate_activity(r,labels[r['id']],library) for r in data['cases']]
        unshared = [r for r in rows if not r['shared'] and not r['reused_result']]
        return dict(kind=KIND+'_activities',sealed_sha256=sha(sealed),truth_sha256=sha(truth),rows=rows,
                    all_cases=activity_summary(rows),unshared_cases=activity_summary(unshared),
                    scope='Fitted minus configured activity at the configured hypothesis only. Shared or reused '
                          'measurements are dependent. No position selection, classification or coverage claim.')
    rows = [evaluate(r,labels[r['id']]) for r in data['cases']]
    unshared = [r for r in rows if not r['shared'] and not r['reused_result']]
    if 'prediction' in (data['version_sha256'] or {}):
        def predictive(cases):
            counts = summary(cases)
            return dict(outcomes=Counter(r.get('prediction','missing') for r in cases),
                        **{k:counts[k] for k in ('total','on_support','off_support','background_only',
                                                'position','distance','full_range')})
        return dict(kind=KIND,sealed_sha256=sha(sealed),truth_sha256=sha(truth),rows=rows,
                    all_cases=predictive(rows),unshared_cases=predictive(unshared),
                    scope='Conditional retention within the whole-record calibration. Open recordings and '
                          'unavailable projections remain unknown. Full ranges count as retained. '
                          'These descriptive fractions do not establish distance precision or coverage.')
    if 'continuous' in (data['version_sha256'] or {}):
        return dict(kind=KIND,sealed_sha256=sha(sealed),truth_sha256=sha(truth),rows=rows,
                    all_cases=continuous_summary(rows),unshared_cases=continuous_summary(unshared),
                    scope='Continuous three-view local fits. Only unique on-ray estimates have errors. '
                          'Extrapolations are separate. No distance intervals or coverage. '
                          'Distinct clock IDs alone do not establish independence from calibration.')
    return dict(kind=KIND,sealed_sha256=sha(sealed),truth_sha256=sha(truth),rows=rows,
                all_cases=summary(rows),unshared_cases=summary(unshared),
                scope='Descriptive results within the two calibrated rays. Point errors condition on a unique '
                      'known-trigger estimate. Retention includes full ranges and zero-Co solutions. '
                      'Unresolved bands and missing estimates bound the descriptive fractions. '
                      'Exposure IDs flag shared inputs. Disjoint labels alone cannot establish independence '
                      'from calibration or experimental coverage.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='mode',required=True)
    freeze = cmd.add_parser('seal')
    freeze.add_argument('--roster',required=True,type=Path)
    compare = cmd.add_parser('score')
    compare.add_argument('--sealed',required=True,type=Path)
    compare.add_argument('--truth',required=True,type=Path)
    for sub in (freeze,compare):
        sub.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    require(args.output.resolve().is_relative_to(ROOT/'.local'),'Keep held-out data in .local.')
    control.preserve(args.output,seal(args.roster) if args.mode=='seal' else score(args.sealed,args.truth))
