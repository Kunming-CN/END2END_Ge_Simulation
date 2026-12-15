"""Check endpoint identifiability at exact category rates under one shared calibration."""
from __future__ import annotations

import argparse
from fractions import Fraction
from pathlib import Path

from gegi_observation_control import preserve
from scenario_workflow import ROOT, read, require, sha

KIND = 'gegi_category_identifiability_v1'
CATEGORIES = ('above','below','guard','line','missing')


def intersect(limits,columns):
    """Exact box intersection with a bound on the sum of exclusive probabilities."""
    low,high = {},{}
    for label in (*CATEGORIES,'trigger'):
        bounds = [limits[name][label] for name in columns]
        low[label] = max(Fraction(a) for a,b in bounds)
        high[label] = min(Fraction(b) for a,b in bounds)
    low['trigger'] = max(low['trigger'],sum(low[k] for k in CATEGORIES))
    high['trigger'] = min(high['trigger'],sum(high[k] for k in CATEGORIES))
    conflicts = {k:float(low[k]-high[k]) for k in low if low[k]>high[k]}
    result = dict(columns=sorted(columns),conflicts=conflicts,
                  trigger_bounds=[float(low['trigger']),float(high['trigger'])])
    if conflicts or high['trigger']<=0:
        return result
    # Construct one common vector. Its exact rational entries form the certificate.
    total = (low['trigger']+high['trigger'])/2
    floor = sum(low[k] for k in CATEGORIES)
    width = sum(high[k]-low[k] for k in CATEGORIES)
    t = (total-floor)/width if width else 0
    values = {k:low[k]+t*(high[k]-low[k]) for k in CATEGORIES}
    require(sum(values.values())==total>0,'The five exclusive probabilities must sum to a positive trigger rate.')
    return dict(result,probabilities={k:str(v) for k,v in values.items()})


def compare(cal,sides):
    # At an endpoint each view uses exactly one physical column, without interpolation.
    endpoints = {name:node['distance_mm'] for side in sides
                 for name,node in zip(cal['profiles'][side]['endpoints'],
                                      (cal['profiles'][side]['nodes'][0],cal['profiles'][side]['nodes'][-1]),strict=True)}
    groups = []
    for pose in zip(*(cal['roster'][key] for key in endpoints),strict=True):
        group = set(pose)
        for old in groups.copy():
            if group & old:
                group.update(old)
                groups.remove(old)
        groups.append(group)
    parts = [intersect(cal['limits'],g) for g in groups]
    same = all('probabilities' in p for p in parts)
    distances = list(endpoints.values())
    return dict(endpoints_mm=endpoints,groups=parts,compatible_equal_rates=same,
                worst_case_mae_lower_bound_mm=(max(distances)-min(distances))/2 if same else None)


def calculate(path):
    cal = read(path)
    require(cal['kind']=='gegi_position_region_v1_calibration' and set(cal['profiles'])=={'left','right'} and
            all(len(columns)==3 for columns in cal['roster'].values()),'Use the two calibrated rays and three poses.')
    return dict(kind=KIND,limits_sha256=sha(path),producer_sha256=sha(__file__),confidence=cal['confidence'],
                comparisons={k:compare(cal,sides) for k,sides in
                             [('left',['left']),('right',['right']),('all',['left','right'])]},
                scope='One common response per detector column within the simultaneous category bounds. '
                      'Identical nonzero Co activity and identical Ba contribution. If all rates coincide, '
                      'the isolated Poisson category experiment cannot separate the endpoints at any exposure. '
                      'The worst-case mean absolute error bound is conditional on this response set. '
                      'It is not a measured resolution or a bound for detailed energy, contact or waveform data.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limits',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    require(args.output.resolve().is_relative_to(ROOT/'.local'),'Keep calibration results in .local.')
    preserve(args.output,calculate(args.limits))
