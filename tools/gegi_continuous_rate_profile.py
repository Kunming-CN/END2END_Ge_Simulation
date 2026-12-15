"""Local joint Co and Ba rate fits to three continuous marked trigger trains.

For a Poisson count K with mean mu, the derivative of E[Y] with respect
to mu is Cov(Y,K)/mu. With independent input populations these are the
population linear-regression slopes of Y on the input counts. Fit that
regression in the original temporal/contact kernel using full acquisitions.
The input counts are known only on the simulation side.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull

from gegi_continuous_pose_rank import features, gram
from gegi_continuous_source_clock import W, bind, bound, read, save, stream

KIND = 'gegi_continuous_rate_profile_v1'


def inside(counts, expected):
    """Flag extrapolation without constraining the rate estimate to its training range."""
    if counts.shape[1]==0:
        return True
    if counts.shape[1]==1:
        return bool(counts.min()<=expected[0]<=counts.max())
    hull = ConvexHull(counts)
    eq = hull.equations
    return bool(np.all(eq[:,:2]@expected+eq[:,2]<=0))


def design(view, point, observed, samples, window):
    co,ba = view['cobalt'][point],view['background']
    mean = np.array([co['known'],ba['known']])
    active = mean>0
    table, trains = [],[observed]
    for schedule,recordings in samples:
        trace = read(recordings[point])
        W.require(trace['schedule']==schedule['binding'] and trace['point'] in (None,point)
                  and trace['readout']['sample_frames_processed']==view['observation']['frames'],
                  'Keep the measured exposure, actual simulated input counts and every trigger.')
        table.append([len(schedule['cobalt'][point]),len(schedule['background'])])
        trains.append(features(trace['cards'],window))
    counts = np.array(table,float)
    W.require(not counts[:,~active].any(),'An absent process cannot supply a simulated current.')
    data = dict(input_counts=table,reference_means=mean.tolist(),
                unavailable_means=[co['unavailable'],ba['unavailable']])
    centered = counts[:,active]
    offset = centered.mean(axis=0)
    x = np.column_stack((np.ones(len(table)),centered-offset))
    if np.linalg.matrix_rank(x)<x.shape[1]:
        return data,None
    # Map (1, relative Co activity, relative initial Ba rate) to fitted
    # trace coefficients. The intercept need not correspond to a quiet trace.
    mapping = np.diag([1.,*mean])[[True,*active]]
    mapping[1:,0] = -offset
    inverse = np.linalg.pinv(x)
    weights = inverse.T@mapping
    residual = np.vstack(([1.,0.,0.],-weights))
    width = view['observation']['watermark_ns']+stream.legacy.SAMPLE_PERIOD_NS
    kernel = gram(trains,width)
    q = residual.T@kernel@residual
    # Residual cross-products for paired changes to the simulation weights.
    cross = (np.eye(len(table))-x@inverse)@kernel[1:]@residual
    return data,(q,weights,cross,mean,active,centered)


def minimum(q):
    """The interior stationary point, the two nonnegative axes and the origin."""
    h = q[1:,1:]
    if np.linalg.matrix_rank(h)<2 or np.linalg.eigvalsh(h)[0]<=0:
        return None
    both = np.linalg.solve(h,-q[1:,0])
    candidates = [np.array([1.,0.,0.])]
    if np.all(both>=0):
        candidates.append(np.r_[1.,both])
    for i in (1,2):
        v = np.array([1.,0.,0.])
        v[i] = max(0.,-q[i,0]/q[i,i])
        candidates.append(v)
    return min(candidates,key=lambda v:v@q@v)


def fit(views, units):
    records = {key:data for key,(data,_) in views.items()}
    if any(model is None for _,model in views.values()):
        return dict(status='unidentified_reference_counts',views=records)
    total = sum(model[0] for _,model in views.values())
    q = (total+total.T)/2
    v = minimum(q)
    if v is None:
        return dict(status='unidentified_rates',views=records,quadratic=q.tolist())
    changes = []
    outside = []
    for key,(data,(local,weights,cross,mean,active,counts)) in views.items():
        expected = v[1:]*mean
        if not inside(counts,expected[active]):
            outside.append(key)
        data.update(fitted_means=expected.tolist(),squared_distance=float(v@local@v))
        changes.append(-2*(weights@v)*(cross@v))
    return dict(status='extrapolated' if outside else 'local_fit',views=records,
                squared_distance=float(v@q@v),controlled_distance=float(q.sum()),
                co_Bq=float(units[0]*v[1]),ba_initial_per_s=float(units[1]*v[2]),
                boundary=bool(np.any(v[1:]==0)),outside=outside,quadratic=q.tolist(),
                reference_influence=np.sum(changes,axis=0).tolist())


def profile(case, clock, batch, window, units):
    designs = {point:{} for point in clock['positions_mm']}
    for key in case['views']:
        view = clock['views'][key]
        obs = view['observation']
        cards = read(obs['record'])['recording']['cards']
        W.require(len(cards)==obs['committed'],'Retain every committed observation.')
        observed = features(cards,window)
        samples = []
        for i,row in enumerate(batch['parts'][key]):
            schedule = read(row['schedule'])
            W.require(schedule['replicate']==i and schedule['view']==key
                      and schedule['declaration']==batch['declaration'],'Keep the paired simulation index.')
            samples.append((dict(schedule,binding=row['schedule']),row['recordings']))
        W.require(len(samples)==batch['replicates'],'Use all reference pairs.')
        for point in designs:
            designs[point][key] = design(view,point,observed,samples,window)
    fits = {key:fit(d,units) for key,d in designs.items()}
    if any('squared_distance' not in row for row in fits.values()):
        return dict(case_id=case['case_id'],status='incomplete',fits=fits,lowest=[])
    best = min(r['squared_distance'] for r in fits.values())
    lowest = [k for k,r in fits.items() if r['squared_distance']==best]
    baseline = np.asarray(fits[lowest[0]]['reference_influence'])
    for row in fits.values():
        delta = np.asarray(row['reference_influence'])-baseline
        row.update(gap=row['squared_distance']-best,
                   paired_reference_se=math.sqrt(len(delta)/(len(delta)-1)*float(delta@delta)))
    status = 'extrapolation_present' if any(r['outside'] for r in fits.values()) else 'local_comparison'
    return dict(case_id=case['case_id'],status=status,fits=fits,lowest=lowest)


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    clock = read(cfg['clock'])
    previous = read(cfg['comparison'])
    batch = read(cfg['reference'])
    matrix = read(clock['matrix'])
    W.require(cfg['kind']==KIND+'_declaration' and previous['clock']==batch['clock']==cfg['clock']
              and previous['reference']==cfg['reference'] and batch['kind']=='gegi_continuous_pose_reference_v1'
              and clock['positions_mm']==previous['positions_mm'] and batch['replicates']>1,
              'Use the original controlled acquisition and its unchanged reference schedules.')
    units = previous['co_Bq'],previous['ba_initial_per_s']
    W.require(all(v['background']['rate_per_s']==units[1] and
                  all(t['rate_per_s']==units[0] for t in v['cobalt'].values()) for v in clock['views'].values()),
              'Require common activity units across all poses.')
    cases = [profile(c,clock,batch,matrix['line']['window_keV'],units) for c in matrix['cases']]
    for c,old in zip(cases,previous['cases'],strict=True):
        W.require(c['case_id']==old['case_id'],'Preserve the original observation IDs.')
        c.update(example=old['example'],distance_mm={k:math.hypot(*clock['positions_mm'][k]) for k in c['lowest']})
        print(c['case_id'],c['status'],c['lowest'],flush=True)
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='exploratory_continuous_rate_profile',
         declaration=declaration,producer=bind(Path(__file__)),clock=cfg['clock'],comparison=cfg['comparison'],
         positions_mm=clock['positions_mm'],rate_units=units,replicates=batch['replicates'],
         cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration),args.output.resolve())
