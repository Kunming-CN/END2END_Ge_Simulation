"""Reopen all archived, isolated Co-only views for the frozen background test."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import gegi_background_test as test
from gegi_paired_interior import W, bind, bound, fixed, read, save

KIND = 'gegi_background_controls_v1'


def run(declaration,folder):
    cfg = read(declaration)
    reference = read(cfg['reference'])
    matrix = read(cfg['matrix'])
    setup = read(matrix['declaration'])
    sample = read(setup['isolated'])
    readout = read(setup['readouts']['observed'])
    schedule = read(sample['schedule'])
    exposures = {r['id']:r for r in schedule['exposures']}
    original = {r['id']:r for r in read(schedule['declaration'])['cases']}
    W.require(cfg['kind']==KIND+'_declaration' and reference['producer']==bind(Path(test.__file__))
              and reference['calibration']==cfg['calibration'] and sample['native']==readout['native']
              and set(exposures)==matrix['observed_ledger'].keys() and sample['exposure_seconds']==matrix['exposure_seconds']
              and not (folder/'COMPLETE.json').exists(),'Keep the entire independent Co-only sample.')
    records = {(v['block'],v['id']):v for v in readout['rows'] if v['triggered']}
    triggers = {k:[] for k in exposures}
    labels = {k:Counter() for k in triggers}
    for ref in matrix['parts']['observed']:
        part = read(ref)
        W.require(part['readout']==setup['readouts']['observed'],'Keep the original measured first marks.')
        for row in part['rows']:
            k = row['block']
            saved = records.pop((k,row['id']))
            W.require(row['adc_sha256']==saved['adc_sha256'],'Use the same recorded waveform.')
            labels[k][row['key']] += 1
            triggers[k].append(dict(first_step_contacts=saved['first_step_contacts'],guard=row['key'].startswith('guard/'),
                                    energy_keV=row['energy_keV'],energy_flags=row['energy_flags']))
    W.require(not records,'Keep all known first triggers.')
    folder.mkdir(parents=True,exist_ok=True)
    cases = []
    for case in matrix['cases']:
        key = case['case_id']
        views = {}
        for j,(pose,block) in enumerate(zip(test.measured.POSES,case['views'],strict=True)):
            view = exposures.pop(block)
            col = matrix['observed_ledger'][block]
            W.require(view['case_id']==key and view['pose']==j and view['n']==col['n']
                      and labels[block]==col['marks'],'Preserve each recorded view and denominator.')
            views[pose] = dict(triggers=triggers[block],unknown=len(col['unknown_ids']))
        raw = dict(kind=test.measured.KIND+'_observation',seconds=sample['exposure_seconds'],views=views)
        obs = fixed(folder/(key+'-observation.json'),raw)
        result = test.infer(bound(cfg['calibration']),reference,bound(obs))
        truth = sample['positions_mm'][original[key]['world_id']]
        cases.append(dict(case_id=key,source_mm=truth,observation=obs,result=result))
    W.require(not exposures and len(cases)==len(original),'Keep every original case.')
    save(folder/'COMPLETE.json',dict(kind=KIND,status='positive_controls',producer=bind(Path(__file__)),
         declaration=declaration,reference=cfg['reference'],calibration=cfg['calibration'],cases=cases,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep measured inputs local.')
    run(bind(args.declaration),args.output.resolve())
