"""Compare the frozen estimators across a matched pair without fitting again."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_pose_range_response import W, bind, read, save

KIND = 'gegi_paired_range_comparison_v1'


def outcomes(rows, truth, activity):
    """Retain boundary estimates, ties, and the possibility of zero cobalt."""
    results = []
    for row in rows:
        if 'source_mm' not in row:
            results.append(dict(status=row['status'],co_Bq=row.get('co_Bq')))
            continue
        rate = row['fit']['cobalt_Bq'] if 'fit' in row else row['co_Bq']
        xyz = row['source_mm']
        results.append(dict(status=row['status'],side=row['side'],source_mm=xyz,
            correct_side=xyz[0]*truth[0]>0,co_Bq=rate,co_error_Bq=rate-activity,
            position_error_mm=math.dist(xyz,truth),distance_mm=math.hypot(*xyz),
            distance_error_mm=math.hypot(*xyz)-math.hypot(*truth)))
    return results


def case(marks_ref, stream_ref, pair):
    marked,continuous = read(marks_ref),read(stream_ref)
    counts = read(marked['count_fit'])
    measurement = read(counts['measurement'])
    recording = read(continuous['recording'])
    schedule = read(recording['schedule'])
    declaration = read(schedule['declaration'])
    transport = read(measurement['transport'])
    cfg = read(transport['declaration'])
    truth = cfg['source_mm']
    activity = read(cfg['cobalt'])['activity_Bq']
    W.require(declaration['transport']==measurement['transport'] and counts['calibration']==pair['count_calibration']
              and counts['response']==pair['response'] and marked['calibration']==pair['marked']
              and truth==counts['source_mm']==marked['source_mm']==continuous['source_mm']
              and recording['native']=={k:measurement[k+'_native'] for k in ('co','ba')}
              and counts['seconds']*1e9==schedule['exposure_ns'] and marked['seconds']==counts['seconds']
              and counts['counts']==measurement['counts'] and marked['profile']['observed']==[sum(r[:-1]) for r in counts['counts']]
              and marked['profile']['unknown']==[r[-1] for r in counts['counts']],
              'Keep the paired models on the same observed currents and complete clocks.')
    co = read(transport['co_schedule'])
    identities = dict(ba=measurement['ba_native'],ba_schedule=transport['ba_schedule'],
        ba_columns=measurement['columns']['ba'],noise=declaration['noise_seeds'],
        exposures=[(v['id'],v['births_ns']) for v in co['exposures']],
        duration=schedule['exposure_ns'],tail=schedule['tail_ns'],
        continuous_calibration=continuous['calibration'],activity=activity)
    profile = counts['estimate']['continuous_range']
    methods = dict(
        counts=dict(status=profile['status'],region=profile['region'],retains_source=counts['retains_source'],
                    solutions=outcomes(profile['maxima'],truth,activity)),
        marked=dict(status=marked['status'],completion=marked['profile']['completion']['status'],
                    solutions=outcomes(marked['profile']['best'],truth,activity)),
        continuous=dict(status=continuous['status'],solutions=outcomes(continuous['best'],truth,activity)))
    result = dict(truth_mm=truth,activity_Bq=activity,transport=measurement['transport'],
                  count_fit=marked['count_fit'],marked_fit=marks_ref,continuous_fit=stream_ref,
                  isolated_unknown=marked['profile']['unknown'],methods=methods,
                  continuous_counts=[r['count'] for r in continuous['views']])
    return result,identities


def run(left_marks, left_stream, right_stream, folder):
    left = read(left_marks)
    measurement = read(read(left['count_fit'])['measurement'])
    cfg = read(read(measurement['transport'])['declaration'])
    pair = read(cfg['pair'])
    a,shared = case(left_marks,left_stream,pair)
    b,other = case(left['right_marks'],right_stream,pair)
    x,y,z = b['truth_mm']
    cal = read(shared['continuous_calibration'])
    W.require(shared==other and a['truth_mm']==pair['source_mm']==[-x,y,z]
              and b['transport']==pair['right'] and cal['prepared']==pair['continuous_preparation']
              and read(read(left_stream)['recording'])['right']==read(right_stream)['recording']
              and not (folder/'COMPLETE.json').exists(),'Use both outcomes on the original paired design.')
    comparisons = {}
    for method in a['methods']:
        first,second = [c['methods'][method]['solutions'] for c in (a,b)]
        if len(first)!=1 or len(second)!=1 or any('source_mm' not in r for r in first+second):
            comparisons[method] = dict(status='no_unique_pair')
            continue
        l,r = first[0],second[0]
        comparisons[method] = dict(status='paired_estimates',both_sides_correct=l['correct_side'] and r['correct_side'],
            left_minus_right_Bq=l['co_Bq']-r['co_Bq'],left_minus_right_mm=l['distance_mm']-r['distance_mm'])
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='matched_source_pair',declaration=cfg['pair'],
         producer=bind(Path(__file__)),left=a,right=b,comparisons=comparisons,scope=pair['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('left-marks','left-stream-fit','right-stream-fit','output'):
        parser.add_argument('--'+key,required=True,type=Path)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Store the paired results locally.')
    run(bind(args.left_marks),bind(args.left_stream_fit),bind(args.right_stream_fit),dest)
