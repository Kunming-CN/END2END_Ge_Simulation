"""Exact conditional two-sample test of an isolated initial-Ba background."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import json
import math
from pathlib import Path

import numpy as np

import gegi_measured_mark_range as measured
from gegi_pose_range_response import W, bind, local, read, save

KIND = 'gegi_background_test_v1'


def features(marks):
    bits = np.array([v['mask'] for v in marks],np.int64)
    energy = np.array([v['energy_keV'] if v['energy_keV'] is not None else np.nan for v in marks])
    vectors = np.column_stack((np.ones(len(marks)),[v['guard'] for v in marks],
                               np.isnan(energy),(bits[:,None]>>np.arange(34))&1))
    vectors /= np.linalg.norm(vectors,axis=1,keepdims=True)
    return vectors,energy


def reference(cal):
    """The ordering is fixed by Co alone, independent of all Ba and observed marks."""
    marks,weights = [],[]
    columns = cal['columns']
    for c in columns.values():
        mass = math.fsum(c['weights'])
        W.require(mass>0 and len(c['marks'])==len(c['weights']),'Keep each measured Co column.')
        marks.extend(c['marks'])
        weights.extend(w/(len(columns)*mass) for w in c['weights'])
    vectors,energy = features(marks)
    return vectors*np.array(weights)[:,None],energy,cal['energy_scale_keV']


def scores(ref,views):
    """Order by pose, then by the original spectral/contact kernel mean."""
    x,e,scale = ref
    known = np.isfinite(e)
    z = np.arctan(np.nan_to_num(e)/scale)/math.pi
    output = []
    for j,view in enumerate(views):
        vectors,energies = features(view['marks'])
        for v,energy in zip(vectors,energies,strict=True):
            if math.isnan(energy):
                similarity = (x[~known]@v).sum()
            else:
                delta = np.abs(z-math.atan(energy/scale)/math.pi)
                similarity = (np.where(known,1.-delta,0.)@(x@v))
            output.append((j,float((1.+similarity)/2)))
    return output


def export(calibration,limits):
    cal,band = read(calibration),read(limits)
    geo = read(band['geometry'])
    matrix = read(geo['matrix'])
    inventory = read(read(matrix['inventory_location'])['inventory'])
    schedule = read(inventory['schedule'])
    W.require(band['source']==calibration and cal['donors']==geo['donors'] and len(cal['donors'])==3
              and len({len(group) for group in cal['donors']})==1
              and schedule['exposure_ns']==matrix['exposure_seconds']*1e9,
              'Ba calibration requires equal total exposure at all three detector poses.')
    ids = [k for group in cal['donors'] for k in group]
    W.require(len(set(ids))==len(ids)==len(schedule['views']) and set(ids)==set(cal['ba']),
              'Use all donors once. Keep the observation independent of them.')
    views,seeds,rates = [],set(),set()
    for group,p,a in zip(cal['donors'],geo['poses_mm'],geo['rotation_y_deg'],strict=True):
        marks = []
        unknown = 0
        for k in group:
            item = schedule['views']['ba-'+k]
            c = cal['ba'][k]
            contract = item['start']['contract']
            W.require(item['view']==k and len(item['births_ns'])==c['n']
                      and contract['position_global_mm']==local(geo['ba_position_mm'],p,a)
                      and contract['policy']=='secular_equilibrium_poisson_daughters_v1',
                      'Use the original Poisson inventory in its own detector frame.')
            seeds.add(item['start']['inventory_seed'])
            rates.add(contract['initial_mean_decay_rate_per_s'])
            marks.extend(c['marks'])
            unknown += c['unknown']
        views.append(dict(marks=marks,unknown=unknown))
    W.require(len(seeds)==len(ids) and len(rates)==1,'Use distinct clocks and the same Ba inventory law.')
    return dict(kind=KIND+'_reference',producer=bind(Path(__file__)),calibration=calibration,limits=limits,
                schedule=inventory['schedule'],confidence=band['confidence'],scores=scores(reference(cal),views),
                known=[len(v['marks']) for v in views],unknown=[v['unknown'] for v in views],
                scope='Condition on total triggers in each sample across three equal views. The Ba activity '
                      'can differ between samples but must be fixed across views in each sample.')


def exact_tail(n,m,gap):
    """Count label paths with maximum |i*m-j*n| at least gap, without random draws."""
    if gap<=0:
        return Fraction(1)
    paths = [1]+[0]*m
    for i in range(n+1):
        for j in range(m+1):
            if abs(i*m-j*n)>=gap:
                paths[j] = 0
            elif j:
                paths[j] += paths[j-1]
    return 1-Fraction(paths[-1],math.comb(n+m,n))


def upper_tail(observed,background,missing,unresolved):
    """An upper p-value over all unknown assignments and ties in the fixed order."""
    a,b = Counter(observed),Counter(background)
    if not a or not b:
        return dict(p_upper=1.,status='insufficient_known_triggers')
    steps = []
    i = j = 0
    for key in sorted(a.keys()|b.keys()):
        i += a[key]
        j += b[key]
        steps.append((i,j))
    upper = Fraction(0)
    for u in range(missing,-1,-1):
        for v in range(unresolved,-1,-1):
            n,m = len(observed)+u,len(background)+v
            # At each observed cutoff use the two closest attainable CDF values.
            # Their separation bounds the completed statistic from below.
            gap = max(max(0,i*m-(j+v)*n,j*n-(i+u)*m) for i,j in steps)
            upper = max(upper,exact_tail(n,m,gap))
            if upper==1:
                return dict(p_upper=1.,status='bounded')
    p = float(upper)
    if Fraction(p)<upper:
        p = math.nextafter(p,1.)
    return dict(p_upper=p,status='bounded')


def infer(calibration,ref,observation):
    W.require(ref['kind']==KIND+'_reference' and ref['producer']==bind(Path(__file__))
              and W.sha(calibration)==ref['calibration']['sha256'],'Use the frozen ordering and Ba reference.')
    raw = W.read(observation)
    views = measured.observation(raw)
    values = scores(reference(W.read(calibration)),views)
    unknown = [v['unknown'] for v in views]
    result = upper_tail(values,list(map(tuple,ref['scores'])),sum(unknown),sum(ref['unknown']))
    alpha = float(Fraction(1)-Fraction(str(ref['confidence'])))
    decision = ('unavailable' if result['status']!='bounded' else
                'background_rejected' if result['p_upper']<=alpha else 'background_not_rejected')
    return dict(kind=KIND,producer=ref['producer'],decision=decision,alpha=alpha,**result,
                observed=[len(v['marks']) for v in views],unknown=unknown,reference_known=ref['known'],
                reference_unknown=ref['unknown'],seconds=raw['seconds'],
                observation_sha256=W.sha(observation),scope=ref['scope']+' A rejection indicates departure '
                'from the specified background model. It cannot identify an isotope or establish a distance.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='mode',required=True)
    prepare = cmd.add_parser('export')
    for name in ('calibration','limits','output'):
        prepare.add_argument('--'+name,type=Path,required=True)
    test = cmd.add_parser('infer')
    for name in ('calibration','reference','observation'):
        test.add_argument('--'+name,type=Path,required=True)
    test.add_argument('--output',type=Path)
    args = parser.parse_args()
    if args.mode=='export':
        result = export(bind(args.calibration),bind(args.limits))
    else:
        result = infer(args.calibration,W.read(args.reference),args.observation)
        result['reference_sha256'] = W.sha(args.reference)
    if args.output:
        W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep samples local.')
        save(args.output,result)
    else:
        print(json.dumps(result,indent=2,allow_nan=False))
