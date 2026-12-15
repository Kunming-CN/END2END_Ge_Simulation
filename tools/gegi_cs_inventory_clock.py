"""Source-clock expectations for the three-view Cs-137 / initial Ba-137m study."""
from __future__ import annotations

import hashlib
import json
import math

from scenario_workflow import require


def decay_budget(activity_Bq,feed,lifetime_ns,exposure_ns,live_ns):
    """Initial deaths end at the input stop. New families retain their physical delays."""
    require(0<=activity_Bq<math.inf and 0<feed<=1 and 0<lifetime_ns<math.inf
            and 0<exposure_ns<=live_ns<math.inf,'Check activity, isomer feeding and clock units.')
    x = exposure_ns/lifetime_ns
    # Integrate 1-exp(-t/tau) over the parent exposure without subtracting two near units.
    new_fraction = (x*(1/2-x*(1/6-x*(1/24-x/120))) if x<1e-3 else 1+math.expm1(-x)/x)
    initial_fraction = -math.expm1(-x)/x
    rate = activity_Bq*feed
    total = rate*(exposure_ns*1e-9)
    tail = -math.expm1(-(live_ns-exposure_ns)/lifetime_ns)
    initial = total*initial_fraction
    return dict(cs_Bq=activity_Bq,feed=feed,lifetime_ns=lifetime_ns,exposure_ns=exposure_ns,live_ns=live_ns,
                initial_rate_per_s=rate,initial_average_per_s=rate*initial_fraction,
                average_ba_per_cs=feed*initial_fraction,initial_deaths=initial,
                new_by_stop=total*new_fraction,new_in_tail=initial*tail)


def from_births(times,feed,lifetime_ns,stop,live):
    """Average over branches and isomer lifetimes at fixed parent times, before transport."""
    by_stop = []
    in_tail = []
    log_none = []
    tail = -math.expm1(-(live-stop)/lifetime_ns)
    for t in times:
        require(0<=t<stop,'Parent births must precede the electronics tail.')
        x = (t-stop)/lifetime_ns
        by_stop.append(-feed*math.expm1(x))
        in_tail.append(feed*math.exp(x)*tail)
        # A parent either bypasses the isomer or leaves a daughter surviving the live window.
        z = (t-live)/lifetime_ns
        log_none.append(z if feed==1 else math.log1p(feed*math.expm1(z)))
    return dict(new_by_stop=math.fsum(by_stop),new_in_tail=math.fsum(in_tail),
                any_new=-math.expm1(math.fsum(log_none)))


def link(inventory,saved):
    """Use the actual paired birth clocks without opening or modifying any ADC records."""
    empty = saved(inventory['prior'])
    ba = saved(inventory['schedule'])
    cs = saved(empty['schedule'])
    source = saved(cs['declaration'])
    stop,live = ba['exposure_ns'],ba['live_time_ns']
    require(live==cs['live_time_ns']==inventory['live_time_ns']==empty['live_time_ns']
            and saved(ba['declaration'])['empty']==inventory['prior']
            and source['source_world_mm']==inventory['cesium_world_mm']==empty['cesium_world_mm'],
            'Use one source position and the paired inventory clock.')
    views = {}
    law = next(iter(ba['views'].values()))['start']['contract']
    p = law['parameters']
    raw = json.dumps(p,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    require(law['policy']=='secular_equilibrium_poisson_daughters_v1'
            and hashlib.sha256(raw).hexdigest()==law['parameters_sha256'],
            'Use the original secular equilibrium parameters.')
    budget = decay_budget(source['activity_Bq'],p['feeding_probability'],p['mean_lifetime_ns'],stop,live)
    for clock in cs['exposures']:
        key = clock['view']
        row = inventory['recordings'][key]
        first = empty['recordings'][key]
        initial = ba['views'][row['inventory']]
        local = initial['start']['contract']
        deaths = initial['births_ns']
        pending = initial['checkpoint']['pending_decay']
        times = clock['births_ns']
        require(key not in views and key==initial['view'] and row['prior']==first['record']
                and clock['id']==initial['cs_id']==first['cesium_block']
                and clock['n']==len(times) and all(0<=t<stop for t in deaths)
                and local==dict(law,position_global_mm=clock['source_mm'])
                and local['cs137_activity_Bq']==budget['cs_Bq']
                and local['initial_mean_decay_rate_per_s']==budget['initial_rate_per_s']
                and (not pending or pending['absolute_decay_time_ns']>=stop),
                'Preserve each parent, initial inventory and detector-relative position.')
        views[key] = dict(cs_births=len(times),initial_deaths=len(deaths),
                          status=row['status'],empty_status=first['status'],
                          **from_births(times,budget['feed'],budget['lifetime_ns'],stop,live))
    require(views.keys()==inventory['recordings'].keys()==empty['recordings'].keys()
            and len(views)==len(ba['views'])
            and sum(x['initial_deaths'] for x in views.values())==inventory['summary']['deaths']
            and sum(x['cs_births'] for x in views.values())==empty['summary']['initial_source_parents'],
            'Retain all three views of every case, including open records.')
    return dict(budget=budget,views=views,parameters_sha256=law['parameters_sha256'])


def project_isolated(summary,seconds,budget):
    """Transform the existing isolated projection, conditional on no new-family current."""
    require(seconds*1e9==budget['exposure_ns'],'Use the exposure duration without the readout tail.')
    for case in summary['cases']:
        case['outer'] = dict(case['outer'])
        for point in case['retained']:
            bounds = case['outer'][point] = dict(case['outer'][point])
            bounds['equilibrium_cs_Bq'] = [None if x is None else x/budget['average_ba_per_cs']
                                           for x in bounds['initial_barium_mean_rate_per_s']]
