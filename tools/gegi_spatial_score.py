"""Score both angular reconstructions on a single fixed exposure after saving the fits."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_spatial_endpoint import KIND as FIT_KIND
from gegi_spatial_inputs import W, bind, read, save


def score(estimates,export):
    fitted = read(estimates)
    fit_cfg = read(fitted['declaration'])
    linked = read(export)
    export_cfg = read(linked['declaration'])
    measurement = read(export_cfg['measurement'])
    transport = read(measurement['transport'])
    setup = read(transport['declaration'])
    protocol = read(setup['protocol'])
    W.require(fitted['kind']==FIT_KIND and fitted['purpose']=='isolated_observation'
              and linked['kind']=='gegi_spatial_observation_v1'
              and fit_cfg['observation']==linked['observation']
              and fit_cfg['calibration']==export_cfg['calibration']==protocol['calibration']==setup['angular']
              and protocol['kind']=='gegi_angular_holdout_v1' and protocol['endpoint']==setup['endpoint']
              and measurement['views']==[v['id'] for v in protocol['views']]
              and measurement['seconds']==fitted['seconds'] and fitted['endpoints']==read(setup['angular'])['endpoints'],
              'Join only the sealed estimates and the matching independent exposure.')
    endpoints = fitted['endpoints']
    name = protocol['endpoint']
    truth = endpoints[name]
    W.require(truth['source_mm']==setup['source_mm'] and truth['side']==setup['side'],
              'Match the source actually used to transport these decays.')
    rows = {}
    for model,r in fitted['models'].items():
        maxima = []
        for key in r['nominal_maxima']:
            estimate = r['known_only'][key]
            point = endpoints[key]
            located = estimate.get('co_Bq',0.)>0
            maxima.append(dict(endpoint=key,co_Bq=estimate.get('co_Bq'),mean_ba_per_s=estimate.get('mean_ba_per_s'),
                side_correct=point['side']==truth['side'] if located else None,
                range_error_mm=point['distance_mm']-truth['distance_mm'] if located else None,
                position_error_mm=math.dist(point['source_mm'],truth['source_mm']) if located else None))
        support = []
        for key,item in r['regions'].items():
            if item['status'] in ('background_permitted','retained'):
                high = item['co_Bq'][1]
                if high is None or high>0:
                    support.append(key)
        status = r['regions'][name]['status']
        rows[model] = dict(known_only=maxima,positive_co=support,background_permitted=r['zero_co_permitted'],
            true_point_possible=None if status=='undecided' else name in support,
            undecided=r['undecided'],unknown=r['missing'],counts=r['values'])
    return dict(kind='gegi_spatial_score_v1',estimates=estimates,export=export,protocol=setup['protocol'],
                producer=bind(Path(__file__)),source=truth,models=rows,independent_exposures=1,scope=protocol['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('estimates','export','output'):
        parser.add_argument('--'+flag,type=Path,required=True)
    args = parser.parse_args()
    path = args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not path.exists(),'Keep the original measured scores.')
    result = score(bind(args.estimates),bind(args.export))
    save(path,result)
    print(result['source'])
    for model,r in result['models'].items():
        print(model,r['known_only'],r['positive_co'],r['background_permitted'],r['true_point_possible'])
