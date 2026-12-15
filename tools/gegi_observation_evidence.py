"""Link scored holdouts to the saved observation after inference."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import gegi_observation_control as control
from local_ui_jobs import ControlError, safe_path

W = control.W


def attachment(root,key):
    control.directory(root,key)
    return safe_path(root,control.OUTPUTS+'/'+key+'/validation.json')


def summary(root,receipt,links):
    def load(ref):
        path = safe_path(root,ref['ref'])
        W.require(ref['ref'].startswith('.local/') and W.sha(path)==ref['sha256'],
                  'The linked validation evidence changed.')
        return W.read(path)
    sealed,scores = load(links['sealed']),load(links['scores'])
    case = links['case']
    source = {r['id']:r for r in sealed['cases']}[case]
    row = {r['id']:r for r in scores['rows']}[case]
    W.require(scores['sealed_sha256']==links['sealed']['sha256'] and
              source['observation']==receipt['id'] and source['result_sha256']==receipt['result_sha256'],
              'Match the sealed estimate and scored case to this observation.')
    result = dict(case=row,scores_sha256=links['scores']['sha256'])
    if 'continuous' in links:
        fit,measurement = load(links['continuous']),load(links['measurement'])
        recording = load(fit['recording'])
        schedule = load(recording['schedule'])
        declaration = load(schedule['declaration'])
        W.require(row['point']=='interval_only' and fit['kind']=='gegi_stream_mark_range_v1'
                  and declaration['transport']==measurement['transport']
                  and declaration['calibration']==fit['calibration'] and fit['source_mm']==row['source_mm']
                  and all(recording['native'][k]==measurement[k+'_native'] for k in ('co','ba')),
                  'Link the same three mixed exposures to the sealed isolated intervals.')
        choices = [dict(side=v['side'],distance_mm=v['distance_mm'],status=v['status'],**error)
                   for v,error in zip(fit['best'],fit['errors'],strict=True) if error is not None]
        result['continuous'] = dict(status=fit['status'],choices=choices,
              counts=[v['count'] for v in fit['views']],committed=[v['committed'] for v in fit['views']],
              result_sha256=links['continuous']['sha256'])
    if 'prefix' in links:
        prefix = load(links['prefix'])
        declaration = load(prefix['declaration'])
        full,measurement = load(declaration['full']),load(links['measurement'])
        recording = load(full['recording'])
        schedule = load(recording['schedule'])
        W.require(prefix['status']=='conditional_open_prefix' and full['status']=='open_observation'
                  and declaration['recording']==full['recording']
                  and load(schedule['declaration'])['transport']==measurement['transport']
                  and all(recording['native'][k]==measurement[k+'_native'] for k in ('co','ba'))
                  and prefix['estimate']['views']==full['views'] and row['group']=='on_support',
                  'Link continuous results from the same exposure and current stores.')
        choices = []
        for fit in prefix['estimate']['best']:
            if 'source_mm' in fit:
                choices.append(dict(side=fit['side'],distance_mm=fit['distance_mm'],status=fit['status'],
                                    error_mm=fit['distance_mm']-row['distance_mm'],
                                    position_error_mm=math.dist(fit['source_mm'],row['source_mm'])))
        result['stream'] = dict(choices=choices,status=prefix['estimate']['status'],
                                counts=[v['count'] for v in full['views']],
                                committed=[v['committed'] for v in full['views']],
                                missing_status=sorted({m['status'] for v in full['views'] for m in v['missing']}),
                                horizons=declaration['horizons'],prefix_sha256=links['prefix']['sha256'])
    return result


def reopen(root,key):
    reply = control.results(root,key)
    try:
        path = attachment(root,key)
        if path.is_file():
            reply['validation'] = summary(root,reply['receipt'],W.read(path))
    except (OSError,KeyError,ValueError,TypeError,ControlError):
        reply['validation_error'] = 'The saved estimate is intact. Its separate validation files are missing or inconsistent.'
    return reply


def link(sealed,scores,case,measurement=None,prefix=None,continuous=None):
    def ref(path):
        return dict(ref=path.resolve().relative_to(W.ROOT).as_posix(),sha256=W.sha(path))
    items = [r for r in W.read(sealed)['cases'] if r['id']==case]
    W.require(len(items)==1 and items[0]['observation'],'Select one scored case with a saved observation.')
    key = items[0]['observation']
    receipt = control.results(W.ROOT,key)['receipt']
    links = dict(sealed=ref(sealed),scores=ref(scores),case=case)
    W.require(bool(measurement)==bool(prefix or continuous) and not (prefix and continuous),
              'Supply the isolated measurement with one matching continuous result.')
    if measurement:
        from gegi_observation_export import export
        observed = control.directory(W.ROOT,key)/'observation.json'
        W.require(export(measurement)==W.read(observed),'Link the original isolated measurement only.')
        links['measurement'] = ref(measurement)
        links['prefix' if prefix else 'continuous'] = ref(prefix or continuous)
    summary(W.ROOT,receipt,links)
    control.preserve(attachment(W.ROOT,key),links)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('sealed','scores','measurement','prefix','continuous'):
        parser.add_argument('--'+name,type=Path,required=name in ('sealed','scores'))
    parser.add_argument('--case',required=True)
    link(**vars(parser.parse_args()))
