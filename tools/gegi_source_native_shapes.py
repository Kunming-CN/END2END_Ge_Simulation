"""Construct normalized numerical mixtures from source-constrained native fits.

All original atoms, orders, reference masses and base floors remain. Only the
local waveform quadratics used to shape continuous atom components are changed.
No histories, noise, physical weights or exact ADC scores are evaluated here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_atom_aware_continuous_proposal as atoms
import gegi_source_native_proposal as native

W = native.W
KIND = 'gegi_source_native_continuous_shapes_v1'


def build(output, plan_path, result_path):
    output, plan_path, result_path = (Path(value).resolve() for value in (output, plan_path, result_path))
    W.require(output.is_relative_to(W.ROOT / '.local') and not output.exists(),
              'Preserve source-native shape evidence; use a new project-local artifact.')
    plan = W.read(plan_path)
    run = W.read(result_path)
    W.require(plan['kind'] == native.KIND and run['plan'] == native.binding(plan_path),
              'Bind the completed native response to this exact declared plan.')
    for item in plan['input_bindings']:
        native._bound(item)
    baseline = W.read(native._bound(plan['baseline_models']))
    kernel = W.read(native._bound(plan['physical_inputs']['kernel']))
    declared = W.read(native._bound(plan['experiment']))
    config = declared['proposal']['continuous_proposal_config']
    rows = {row['case_id']: row for row in run['cases']}
    W.require(set(rows) == {row['case_id'] for row in plan['cases']},
              'Retain every original line/order, including unavailable native cases.')
    cases, models, shapes_by_line = [], {}, {}
    bindings = [native.binding(plan_path), native.binding(result_path), plan['baseline_models']]
    for case in plan['cases']:
        row = rows[case['case_id']]
        result = W.read(native._bound(row['result']))
        bindings.append(row['result'])
        if row.get('arrays') is not None:
            native._bound(row['arrays']); bindings.append(row['arrays'])
        metric = result.get('local_metrics', {}).get('full9')
        available = (result.get('response_status') == 'available' and metric is not None
                     and metric['status'] == 'available')
        summary = dict(case_id=case['case_id'], original_trigger_id=plan['original_trigger_id'],
            incident_keV=case['incident_keV'], stratum_id=case['stratum_id'],
            interaction_order=case['interaction_order'], atom_identity=case['atom_identity'],
            optimization_status=result.get('optimization_status', result.get('status')),
            response_status=result.get('response_status', 'unavailable'),
            shape_status='available' if available else 'unavailable_local_shape', result=row['result'])
        if available:
            point = np.asarray(result['parameters'], dtype=float)
            mean = point + np.asarray(metric['shift'], dtype=float)
            covariance = np.asarray(metric['metric'], dtype=float)
            W.require(point.shape == (9,) and np.isfinite(mean).all() and covariance.shape == (9, 9),
                      'Retain the finite native full9 point and numerical local covariance.')
            np.linalg.cholesky(covariance)
            summary.update(accepted_full9=point.tolist(), proposal_mean=mean.tolist(),
                           native_objective_chi2=result['native_objective_chi2'])
            shapes_by_line.setdefault(case['stratum_id'], []).append(dict(
                site_permutation=case['interaction_order'], mean=mean.tolist(), joint_metric=covariance.tolist()))
        cases.append(summary)
    available = all(row['shape_status'] == 'available' for row in cases)
    if available:
        for key, entry in baseline['models'].items():
            base = entry['base_model']
            order_shapes = shapes_by_line[key]
            W.require([row['site_permutation'] for row in order_shapes] == [[0, 1], [1, 0]],
                      'A native continuous mixture requires both original photon orders.')
            shape = dict(order_shapes=order_shapes, plan=native.binding(plan_path), result=native.binding(result_path))
            model = atoms.build_model(base, kernel, entry['incident_keV'], plan['source_position_mm'],
                base_mass_fraction=config['base_mass_fraction'], nonlinear_energy=plan['nonlinear_energy'],
                numerical_shape=shape)
            original = entry['complete_atom_model']
            for old, new in zip(original['components'], model['components'], strict=True):
                W.require([child.get('atom_anchor') for child in old['subcomponents']] ==
                          [child.get('atom_anchor') for child in new['subcomponents']] and
                          old['subcomponents'][0] == new['subcomponents'][0],
                          'Source-native shaping must retain every original atom and the complete base floor.')
            models[key] = dict(incident_keV=entry['incident_keV'], line_mass=entry['line_mass'],
                               base_model=base, continuous_model=model)
    status = ('available' if available else 'unknown_native_response' if
              any(row['response_status'] == 'unknown' for row in cases) else 'unavailable_local_shape')
    document = dict(kind=KIND, status=status, original_trigger_id=plan['original_trigger_id'],
        original_fit=deepcopy(plan['original_fit']), source_adc_identity=plan['source_adc_identity'],
        source_position_mm=plan['source_position_mm'], incident_lines_keV=plan['incident_lines_keV'],
        line_masses=plan['line_masses'], physical_inputs=plan['physical_inputs'], archive=plan['archive'],
        plan=native.binding(plan_path), result=native.binding(result_path), cases=cases, models=models,
        input_bindings=bindings + plan['input_bindings'],
        source_sha256={'tools/' + name: W.sha(Path(__file__).with_name(name)) for name in
                      ('gegi_source_native_shapes.py', 'gegi_atom_aware_continuous_proposal.py')},
        scope='Normalized continuous proposal only. Native Gaussian residuals are relinearized on declared '
              'source/atom constraints. Original atoms, both orders, full-support floors, q_atom guidance, '
              'physical target and original IDs remain. Unavailable orders prevent this new proposal from '
              'being sampled. No source accuracy, probability, distance or interval coverage is established.')
    native._new(output, document)
    return dict(kind=KIND, status=status, artifact=native.binding(output), cases=len(cases), models=len(models))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['build'])
    parser.add_argument('output', type=Path)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--result', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.output, args.plan, args.result), allow_nan=False))


if __name__ == '__main__':
    main()
