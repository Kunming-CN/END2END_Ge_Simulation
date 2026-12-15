"""Activity changes at the parent clock of a continuous mixed calibration."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

from gegi_continuous_source_clock import W,bind,bound,read,save

KIND = 'gegi_spatial_activity_v1'


def transfer(law,n,rate):
    """Scaling all rates of one species leaves conditional marks, times and noise unchanged."""
    W.require(type(n) is int and n>=0 and math.isfinite(rate) and rate>=0 and law['rate_per_s']>0,
              'Use actual qualified arrivals and a nonnegative rate.')
    scale = rate/law['rate_per_s']
    mean = law['known']
    W.require(mean>0 or not n,'Positive arrivals require a nonempty parent bank.')
    # A zero multiplier with positive multiplicity has zero mass, not a finite log weight.
    log_weight = None if not scale and n else mean*(1-scale)+(n*math.log(scale) if n else 0.)
    return dict(log_weight=log_weight,log_second_moment=mean*(scale-1)**2,
                log_no_missing=-scale*law['unavailable'])


def joint(laws,counts,rates):
    """The known-input likelihood ratio and probability of no missing input are separate."""
    parts = [transfer(law,n,r) for law,n,r in zip(laws,counts,rates,strict=True)]
    weight = None if any(v['log_weight'] is None for v in parts) else math.fsum(v['log_weight'] for v in parts)
    return dict(log_weight=weight,log_second_moment=math.fsum(v['log_second_moment'] for v in parts),
                log_no_missing=math.fsum(v['log_no_missing'] for v in parts))


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    prediction = read(cfg['prediction'])
    cal = read(prediction['calibration'])
    clock = read(cal['clock'])
    ensemble = read(cal['weighted'])
    split = read(cfg['split'])
    W.require(cfg['kind']==KIND+'_declaration' and prediction['kind']=='gegi_spatial_stream_prediction_v1'
              and split['calibration']==prediction['calibration'] and split['clock']==cal['clock']==ensemble['clock'],
              'Use the continuous angular training banks and actual qualified arrival means.')
    rates = cal['co_Bq'],cal['ba_initial_per_s']
    groups,summary = {},Counter()
    for pose,params in zip(cal['poses'],prediction['poses'],strict=True):
        for i in params['indices']:
            r = pose['rows'][i]
            key,rep,point = r['view'],r['replicate'],r['point']
            view = clock['views'][key]
            block = ensemble['parts'][key][rep]
            W.require(key!=f"{split['reserved_cohort']}-{view['pose']}" and i not in params['reserved']
                      and not view['observation']['open'] and r['record']==block['recordings'][point]
                      and r['schedule']==block['schedule'],'Keep reserved data separate from training.')
            batch = read(r['schedule'])
            trace = read(r['record'])
            signals = trace['added'] if 'added' in trace else batch['cobalt'][point]
            counts = len(signals),len(batch['background'])
            laws = view['cobalt'][point],view['background']
            W.require(counts==(r['co'],r['ba']) and tuple(v['rate_per_s'] for v in laws)==rates
                      and trace['schedule']==r['schedule'] and trace['readout']['accepted_trigger_count']==len(r['marks']),
                      'Keep the qualified arrival counts distinct from the measured triggers.')
            base = joint(laws,counts,rates)
            ba_only = joint(laws,counts,(0.,rates[1]))
            co_only = joint(laws,counts,(rates[0],0.))
            W.require(base['log_weight']==base['log_second_moment']==0.
                      and math.isclose(math.exp(base['log_no_missing']),math.prod(v['no_missing'] for v in laws))
                      and (ba_only['log_weight'] is None)==bool(counts[0])
                      and (co_only['log_weight'] is None)==bool(counts[1]),'Preserve pure-source mass including zeros.')
            part = groups.setdefault(key,{}).setdefault(rep,dict(schedule=r['schedule'],pose=r['pose'],
                                     ba=counts[1],background_record=None,points={}))
            W.require(part['schedule']==r['schedule'] and part['ba']==counts[1] and point not in part['points'],
                      'Keep one background and one noise history per training schedule.')
            if not counts[0]:
                W.require(trace['point'] is None and part['background_record'] in (None,r['record']),
                          'Reuse the identical background trace on a shared schedule.')
                part['background_record'] = r['record']
            part['points'][point] = dict(record=r['record'],co=counts[0],nominal=base,ba_only=ba_only,co_only=co_only)
            summary.update(references=1,zero_co_rows=int(not counts[0]),zero_ba_rows=int(not counts[1]))
    roster = {}
    for key,group in sorted(groups.items()):
        roster[key] = []
        for rep in range(split['replicates']):
            item = group[rep]
            W.require(item['points'].keys()==clock['positions_mm'].keys(),'Keep all four paired positions.')
            roster[key].append(dict(replicate=rep,**item))
            summary.update(schedules=1,background_available=int(item['background_record'] is not None),
                           background_missing=int(item['background_record'] is None))
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,clock=cal['clock'],
                rates_per_s=rates,groups=roster,summary=summary,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    dest = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not dest.exists(),'Use a fresh local activity result.')
    result = build(bind(path))
    save(dest,result)
    print(result['summary'])
