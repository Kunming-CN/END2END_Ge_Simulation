"""Combine disjoint, exactly matched native center-template banks without drift."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np

import gegi_joint_calibration as calibration
import scenario_workflow as W

KIND='gegi_merged_native_center_calibration_v1'


def merge(inputs, output, *, validation=None):
    W.require(len(inputs)>=2,'Select at least two disjoint center-calibration archives.')
    output=Path(output);W.require(not output.exists(),'Choose a new merged calibration file; original archives are preserved.')
    baseline=None;requested=set();templates={};sources=[]
    for path in map(Path,inputs):
        manifest,bank,content_sha,archive_sha=calibration.load(path)
        W.require(manifest.get('native_response_identity') is not None,
                  'Merged templates require an explicit native response identity; legacy banks cannot be relabeled.')
        if baseline is None:baseline=manifest
        W.require(all(manifest[key]==baseline[key] for key in
                  ('identity','native_response_identity','channels','feature_scales','axes','units')),
                  'Center banks differ in native response, field, electrode, digital or feature-scale identity.')
        cells=set(map(tuple,manifest['requested_cells']))
        W.require(not requested.intersection(cells),'Center-bank requested cells overlap; choose one original producer per cell.')
        requested.update(cells);templates.update(bank)
        sources.append({'filename':path.name,'archive_sha256':archive_sha,'content_sha256':content_sha,
            'requested_cells':manifest['requested_cells'],'calibrated_cells':manifest['calibrated_cells'],
            'missing_cells':manifest['missing_cells'],'provenance':manifest['provenance']})
    provenance={'kind':KIND,'source_archives':sources,
        'source_sha256':{'gegi_merge_center_calibration.py':W.sha(__file__),
                         'gegi_joint_calibration.py':W.sha(calibration.__file__)},
        'scope':'Exact reuse of disjoint center templates; no new drift, interpolation nodes or off-center calibration.'}
    if validation is not None:
        record=W.read(Path(validation));bound=[source for source in sources
            if source['archive_sha256']==record.get('calibration_archive_sha256')]
        W.require(len(bound)==1 and record.get('status')=='passed_identity_and_census' and
                  record['candidate_imaging_admission']['native_response_identity']==baseline['native_response_identity'],
                  'Independent validation is not bound to one of the exact source banks.')
        provenance['independent_validation']={'report_sha256':W.sha(validation),
            'source_archive_sha256':bound[0]['archive_sha256'],'validated_cells':bound[0]['calibrated_cells'],
            'holdout_validation':record['holdout_validation'],
            'scope':'Only the named source cells have these independent depth controls; no validation is inferred for the other merged cells.'}
    manifest,content_sha=calibration.save(output,identity=baseline['identity'],channels=baseline['channels'],
        scales=baseline['feature_scales'],requested=sorted(requested),templates=templates,provenance=provenance,
        native_response_identity=baseline['native_response_identity'])
    loaded,restored,_,archive_sha=calibration.load(output)
    W.require(set(restored)==set(templates) and all(
        restored[cell].center_v_per_keV.tobytes()==template.center_v_per_keV.tobytes()
        for cell,template in templates.items()),'Merged native template bytes differ from their original cell bank.')
    return {'kind':KIND,'status':'verified_exact','requested_cells':loaded['requested_cells'],
        'calibrated_cells':loaded['calibrated_cells'],'missing_cells':loaded['missing_cells'],
        'archive_sha256':archive_sha,'content_sha256':content_sha,'source_archives':sources,
        'source_template_bytes_preserved':True,'native_drift_executed':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,action='append',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--validation',type=Path)
    args=parser.parse_args();result=merge(args.input,args.output,validation=args.validation)
    print(json.dumps({key:result[key] for key in ('status','archive_sha256','source_template_bytes_preserved')}) )


if __name__=='__main__':main()
