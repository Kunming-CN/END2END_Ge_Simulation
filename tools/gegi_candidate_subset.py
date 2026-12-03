"""Project explicit original IDs from saved fits and matching M1 derivatives."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import gegi_candidate_records as records
import gegi_candidate_storage as storage
import scenario_workflow as W

SCOPE = 'explicit_selected_candidates'
SOURCE_FILES = ('gegi_candidate_subset.py', 'gegi_candidate_records.py', 'gegi_position_measure.py',
                'gegi_continuous_plane.py', 'gegi_joint_imaging.py', 'gegi_imaging.py',
                'gegi_candidate_storage.py', 'gegi_event_store.py', 'gegi_candidate_reconstruction.py')
SETTINGS = ('z_mm', 'extent_mm', 'step_mm', 'sigma_deg', 'plane_prior')


def identity(request):
    """The saved numerical recipe excludes transient job and driver state."""
    return {key: request[key] for key in ('report_sha256', 'calibration_sha256', 'source_analysis_id',
        'source_analysis_sha256', 'selected_original_trigger_ids', 'interaction_results', 'source_sha256', *SETTINGS)}


def read_interactions(root, bindings):
    import gegi_candidate_reconstruction as reconstruction
    result = {}
    for binding in bindings:
        path = W.safe_path(root, binding['ref'])
        W.require(W.sha(path) == binding['sha256'], 'A selected saved interaction result changed. Reopen the saved results.')
        request = W.read(path.parent/'request.json')
        row = reconstruction.completed(path.parent, request)
        tid = binding['original_trigger_id']
        W.require(row is not None and row['original_trigger_id'] == tid and tid not in result,
                  'Select one sealed interaction result per original trigger ID.')
        result[tid] = row
    return result


def run(request_path, output):
    request_path, output = Path(request_path), Path(output)
    request = W.read(request_path)
    ids = request['selected_original_trigger_ids']
    W.require(type(ids) is list and ids and ids == sorted(set(ids)) and all(type(tid) is int and tid > 0 for tid in ids),
              'Choose distinct positive original candidate IDs.')
    run = W.safe_path(W.ROOT, request['run_ref'])
    W.require((request['source_analysis_id'] is None) == (request['source_analysis_sha256'] is None),
              'Supply both saved source-map fields, or leave both empty to use sealed interactions.')
    report_path = run/'candidate-acquisition.json'; report = W.read(report_path)
    archive = run/storage.ARCHIVE_NAME
    W.require(W.sha(report_path) == request['report_sha256'] and
              W.sha(archive) == report['artifacts'][storage.ARCHIVE_NAME]['sha256'] and
              W.sha(W.safe_path(W.ROOT, request['calibration_ref'])) == request['calibration_sha256'],
              'The selected acquisition, archive or center calibration changed.')
    saved = None
    if request['source_analysis_id'] is not None:
        source = W.safe_path(run, request['source_analysis_id'])
        W.require(W.sha(source) == request['source_analysis_sha256'], 'The selected source map changed. Reopen it.')
        with gzip.open(source, 'rt', encoding='utf-8') as stream:
            saved = json.load(stream)
        W.require(saved['input_sha256']['acquisition'] == request['report_sha256'] and
                  saved['input_sha256']['candidate_store'] == report['artifacts'][storage.ARCHIVE_NAME]['sha256'] and
                  saved['input_sha256']['calibration'] == request['calibration_sha256'],
                  'Reuse a source map bound to this acquisition and matching center calibration.')
    interactions = read_interactions(W.ROOT, request['interaction_results'])
    result = records.selected_map(saved, archive, ids, interactions,
                                  source_report=report, source_input_sha256={
                                      'acquisition':request['report_sha256'],
                                      'candidate_store':report['artifacts'][storage.ARCHIVE_NAME]['sha256'],
                                      'calibration':request['calibration_sha256']},
                                  **{key: request[key] for key in SETTINGS})
    result['candidate_analysis']['subset_recipe'] = identity(request)
    result['candidate_analysis']['source_analysis_id'] = request['source_analysis_id']
    result['candidate_analysis']['source_analysis_sha256'] = request['source_analysis_sha256']
    result['candidate_analysis']['interaction_result_bindings'] = request['interaction_results']
    W.require({ref: W.sha(W.safe_path(W.ROOT, 'tools/'+ref)) for ref in SOURCE_FILES} == request['source_sha256'],
              'The selected-map implementation changed while it was running.')
    with output.open('xb') as target:
        with gzip.GzipFile(fileobj=target, mode='wb', mtime=0) as stream:
            stream.write(W.encoded(result))
    return {'status': 'completed', 'selected_original_trigger_ids': ids,
            'analysis_sha256': W.sha(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.request, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
