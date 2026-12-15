"""Symmetric rank comparison of committed three-pose trigger trains."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

from gegi_continuous_source_clock import W, bind, read, save, stream

KIND = 'gegi_continuous_pose_rank_v1'


def features(cards, window):
    """One unit vector per card, including those without an energy estimate."""
    result = np.zeros((len(cards),40))
    times = np.empty(len(cards))
    for i,card in enumerate(cards):
        times[i] = card['trigger_time_ns']
        e = card['energy_keV']
        guards = card['guard_contact_ids']
        if guards or 'guard_collection' in card['event_energy_flags']:
            category = 1
        elif e is None:
            category = 2
        else:
            category = 3 if e<window[0] else 4 if e<window[1] else 5
        result[i,[0,category]] = 1.
        for contact in (*guards,*card['x_collecting_strips'],*card['y_collecting_strips']):
            W.require(1<=contact<=34,'Use the measured contact IDs.')
            result[i,5+contact] = 1.
    return times, result/np.sqrt(result.sum(axis=1,keepdims=True))


def gram(trains, width_ns):
    """Sum the triangular temporal kernel times the card cosine over all pairs."""
    n = len(trains)
    matrix = np.empty((n,n))
    for i,(t,x) in enumerate(trains):
        for j in range(i+1):
            s,y = trains[j]
            time_weight = np.maximum(0.,1.-np.abs(t[:,None]-s[None,:])/width_ns)
            matrix[i,j] = matrix[j,i] = np.sum(time_weight*(x@y.T))
    return matrix


def rank(views,confidence):
    joint = sum(views)
    n = len(joint)
    means = [math.fsum(row)/n for row in joint]
    center = math.fsum(means)/n
    distances = [float(joint[i,i]-2*mean+center) for i,mean in enumerate(means)]
    upper = sum(d>=distances[0] for d in distances)
    return dict(squared_distances=distances,upper_rank=upper,denominator=n,
                retained=upper/n>1-confidence)


def compare(case, clock, reference, settings, window):
    observed,by_point,views = {},{},{}
    for key in case['views']:
        obs = clock['views'][key]['observation']
        data = read(obs['record'])['recording']
        W.require(len(data['cards'])==obs['committed'] and
                  data['readout']['sample_frames_processed']==obs['frames'],
                  'Require the original acquisition interval and all committed cards.')
        observed[key] = features(data['cards'],window)
        views[key] = dict(committed=obs['committed'],frames=obs['frames'],open=obs['open'],
                          watermark_ns=obs['watermark_ns'])
    for point in clock['positions_mm']:
        matrices,counts = [],{}
        for key in case['views']:
            obs = views[key]
            trains = [observed[key]]
            counts[key] = []
            for sample in reference['parts'][key]:
                replica = read(sample['recordings'][point])
                stats = replica['readout']
                W.require(replica['schedule']==sample['schedule'] and replica['point'] in (None,point)
                          and stats['sample_frames_processed']==obs['frames']
                          and stats['status']==('open' if obs['open'] else 'completed')
                          and stats['accepted_trigger_count']==len(replica['cards']),
                          'Compare exactly matched exposures, including zero triggers.')
                trains.append(features(replica['cards'],window))
                counts[key].append(len(replica['cards']))
            W.require(len(trains)==settings['replicates']+1,'An incomplete ensemble cannot be ranked.')
            matrices.append(gram(trains,obs['watermark_ns']+stream.legacy.SAMPLE_PERIOD_NS))
        by_point[point] = dict(**rank(matrices,settings['confidence']),reference_counts=counts)
    retained = [k for k,v in by_point.items() if v['retained']]
    distances = sorted({math.hypot(*clock['positions_mm'][k]) for k in retained})
    return dict(case_id=case['case_id'],views=views,by_point=by_point,retained=retained,distances_mm=distances)


def run(reference, folder):
    batch = read(reference)
    cfg = read(batch['declaration'])
    clock = read(cfg['clock'])
    matrix = read(cfg['matrix'])
    law = read(clock['declaration'])
    W.require(batch['kind']=='gegi_continuous_pose_reference_v1' and batch['clock']==cfg['clock']
              and batch['replicates']==cfg['replicates']==19 and cfg['confidence']==matrix['confidence']==.95
              and batch['parts'].keys()==clock['views'].keys(), 'Keep the declared finite ensemble.')
    cases = [compare(c,clock,batch,cfg,matrix['line']['window_keV']) for c in matrix['cases']]
    # Only now use the configured position to describe inclusion or exclusion.
    prior = read(clock['inventory'])
    for c,truth in zip(cases,prior['cases'],strict=True):
        W.require(c['case_id']==truth['case_id'],'Keep the original exposure assignment.')
        c['example'] = truth['example']
        c['contains_example'] = truth['example'] in c['retained']
        print(c['case_id'],c['retained'],c['contains_example'],flush=True)
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='controlled_continuous_reference_comparison',
         producer=bind(Path(__file__)),reference=reference,clock=cfg['clock'],positions_mm=clock['positions_mm'],
         co_Bq=law['co_Bq'],ba_initial_per_s=law['ba_initial_per_s'],confidence=cfg['confidence'],
         cases=cases,score=cfg['score'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.reference.resolve()),args.output.resolve())
