"""Bound actual native full9 shape centers without truncating physical/q support.

This independent derivative consumes a sealed complete bounded-native shape
artifact and its exact plan/run. The existing box-LS mean algorithm changes
only each local full9 numerical center, then the existing atom-model builder
projects every original atom under that new center and unchanged covariance.
No native response, fit, history/noise draw, ADC score or old output is changed.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_multimode_bounded_shapes as centers
import gegi_saved_multimode_prepare as histories

driver = histories.bounded_native
native = driver.native
atoms = driver.source_adapter.atoms
W = native.W
KIND = 'gegi_bounded_native_shape_centers_v1'


def _center(mean, covariance, bounds, accepted, scales):
    """Reuse the original center QP with the actual accepted native point."""
    result = centers.bounded_mean(mean, covariance, bounds, accepted, scales)
    # The reused helper's original_fit names describe its original M1 caller.
    # Here the feasible start is explicitly the actual accepted native point.
    for old, new in (
        ('original_fit_mean', 'native_accepted_full9'),
        ('unbounded_shift_from_original_fit', 'unbounded_shift_from_native_accepted_point'),
        ('shift_from_original_fit', 'shift_from_native_accepted_point')):
        if old in result:
            result[new] = result.pop(old)
    result['helper_feasible_point_role'] = 'actual_accepted_native_full9_not_an_M1_refit'
    return result


def build(output, shapes_binding, plan_binding, result_binding):
    """Save one complete derivative with new center/projection provenance.

    This executes one new center QP per available native case and existing
    complete-atom model projection. It never reruns a native/fit/score stage.
    The compatible SHAPES_KIND continues to identify the complete model family;
    derivation_kind/numerical_center_algorithm identify this distinct producer.
    """
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not output.exists(),
              'Preserve all raw/native shapes; choose a new project-local derivative artifact.')
    parent = W.read(native._bound(shapes_binding))
    plan = W.read(native._bound(plan_binding))
    run = W.read(native._bound(result_binding))
    ids = [case['case_id'] for case in plan['cases']]
    W.require(parent.get('kind') == driver.SHAPES_KIND and parent.get('derivation_kind') is None
        and parent['plan'] == plan_binding and parent['result'] == result_binding
        and plan['kind'] == driver.PLAN_KIND and run['kind'] == driver.RUN_KIND
        and run['plan'] == plan_binding
        and parent['algorithm_identity'] == plan['algorithm_identity'] == run['algorithm_identity']
        and [row['case_id'] for row in parent['cases']] == ids,
        'Bind the original raw bounded-native shapes and exact complete plan/run algorithm.')
    result = deepcopy(parent)
    algorithm = {'kind': KIND, 'numerical_guidance_method': centers.METHOD,
        'certificate_policy': centers.CERTIFICATE_POLICY,
        'producer': native.binding(__file__), 'mean_helper': native.binding(centers.__file__),
        'box_solver': native.binding(centers.bounded.__file__),
        'atom_projection': native.binding(atoms.__file__),
        'bounds_role': 'Original fit/cell closed box constrains only each full9 numerical center; no support truncation.'}
    center_count = 0
    if parent['status'] == 'available':
        # Reuse the existing complete-model admission, without a second model
        # loader or rebuilding any old models during identity authentication.
        experiment = W.read(native._bound(plan['experiment']))
        admitted, _, admitted_plan = histories.load_models(experiment, shapes_binding)
        W.require(admitted == parent and admitted_plan == plan,
                  'The admitted complete models must be the exact declared raw shape/plan pair.')
        plans = {case['case_id']: case for case in plan['cases']}
        order_shapes = {}
        for stratum, model in parent['models'].items():
            if model['branch'] != 'escape':
                continue
            for entry in model['modes']:
                shape = entry['continuous_model']['atom_aware_continuous']['native_numerical_shape']
                for order in shape['order_shapes']:
                    key = (stratum, entry['mode_id'], tuple(order['site_permutation']))
                    W.require(key not in order_shapes, 'Retain exactly one original native shape per mode/line/order.')
                    order_shapes[key] = order
        groups = {}
        for summary in result['cases']:
            case = plans[summary['case_id']]
            row = W.read(native._bound(summary['result']))
            metric = row['local_metrics']['full9']
            order = order_shapes[(case['stratum_id'], case['mode_id'], tuple(case['interaction_order']))]
            accepted = row['parameters']
            W.require(row['case_id'] == case['case_id'] and row['interaction_order'] == case['interaction_order']
                and row['incident_keV'] == case['incident_keV']
                and row['source_position_mm'] == plan['source_position_mm']
                and row['response_status'] == metric['status'] == 'available'
                and summary['accepted_full9'] == accepted and summary['proposal_mean'] == order['mean']
                and metric['metric'] == order['joint_metric'],
                'Use the exact current native case, accepted point, raw mean and unchanged full9 covariance.')
            numerical = _center(order['mean'], order['joint_metric'], case['bounds'],
                                accepted, metric['parameter_scales'])
            center_count += 1
            summary.update(parent_shape_status=summary['shape_status'],
                original_unbounded_proposal_mean=deepcopy(summary['proposal_mean']),
                numerical_center_derivation=numerical,
                shape_status='available' if numerical['status'] == 'available' else 'unavailable_bounded_native_center',
                proposal_mean=deepcopy(numerical['numerical_mean']))
            if numerical['status'] == 'available':
                groups.setdefault((case['stratum_id'], case['mode_id']), []).append({
                    'site_permutation': deepcopy(case['interaction_order']),
                    'mean': deepcopy(numerical['numerical_mean']),
                    'joint_metric': deepcopy(order['joint_metric']),
                    'center_case_id': case['case_id']})
        available = bool(result['cases']) and all(row['shape_status'] == 'available' for row in result['cases'])
        result['models'] = {}
        if available:
            kernel = W.read(native._bound(plan['physical_inputs']['kernel']))
            settings = experiment['proposal']['continuous_proposal_config']
            for stratum, original in parent['models'].items():
                model = deepcopy(original)
                if model['branch'] == 'escape':
                    for entry in model['modes']:
                        orders = groups[(stratum, entry['mode_id'])]
                        W.require([order['site_permutation'] for order in orders] == [[0, 1], [1, 0]],
                                  'Keep both original photon orders for every updated native mode/line.')
                        shape = {'order_shapes': orders, 'plan': deepcopy(plan_binding),
                            'result': deepcopy(result_binding), 'mode_id': entry['mode_id'],
                            'algorithm_identity': deepcopy(plan['algorithm_identity']),
                            'numerical_center_algorithm': deepcopy(algorithm),
                            'parent_shapes': deepcopy(shapes_binding)}
                        corrected = atoms.build_model(entry['base_model'], kernel, model['incident_keV'],
                            plan['source_position_mm'], base_mass_fraction=settings['base_mass_fraction'],
                            nonlinear_energy=plan['nonlinear_energy'], numerical_shape=shape)
                        for old, new in zip(entry['continuous_model']['components'], corrected['components'], strict=True):
                            W.require(old['site_permutation'] == new['site_permutation'] and old['mass'] == new['mass']
                                and [child.get('atom_anchor') for child in old['subcomponents']] ==
                                    [child.get('atom_anchor') for child in new['subcomponents']]
                                and old['subcomponents'][0] == new['subcomponents'][0],
                                'Retain every original atom, photon-order mass and exact positive full-support base floor.')
                        entry['continuous_model'] = corrected
                    model['numerical_center_algorithm'] = deepcopy(algorithm)
                # Absorption branches, base models and mode masses are copied
                # byte-for-byte as JSON values; no physical density is changed.
                result['models'][stratum] = model
    else:
        available = False
        result['models'] = {}
    result.update(status='available' if available else 'unavailable_complete_bounded_native_centers',
        derivation_kind=KIND, numerical_center_algorithm=algorithm,
        parent_shapes=deepcopy(shapes_binding), parent_shape_status=parent['status'],
        parent_source_sha256=deepcopy(parent['source_sha256']),
        center_subproblems_attempted=center_count,
        center_qp_solver_records=sum('solver' in row.get('numerical_center_derivation', {}) for row in result['cases']),
        case_status_counts=dict(Counter(row['shape_status'] for row in result['cases'])),
        input_bindings=histories.declared.flat_bindings(parent['input_bindings'], shapes_binding,
            plan_binding, result_binding, algorithm),
        source_sha256={'tools/'+Path(module.__file__).name: W.sha(module.__file__)
            for module in (centers, centers.bounded, atoms, histories, driver)}
            | {'tools/'+Path(__file__).name: W.sha(__file__)},
        native_started=False, fit_updated=False, samples_drawn=False,
        noise_drawn=False, likelihood_recomputed=False,
        scope='Complete bounded-native model-family derivative with a separate center algorithm/producer. '
            'Actual accepted native full9 points and unchanged local covariances define new box-LS '
            'centers in the exact original fit/cell boxes. The full-support Student-t distributions '
            'are not truncated. The existing complete-atom projection constructs new normalized '
            'numerical shapes/weights; physical atom anchors, mode/order masses, exact base floors, '
            'base atom guidance, absorption branches and physical targets remain. Native solver '
            'stopping states and original M1 unknowns are unchanged. Any unavailable case prevents '
            'the whole new model set; no subset is renormalized. No new native/fit/noise/ADC '
            'score/history, stable source inference or calibrated uncertainty is supplied.')
    native._new(output, result)
    return {'kind': driver.SHAPES_KIND, 'derivation_kind': KIND, 'status': result['status'],
        'artifact': native.binding(output), 'case_count': len(result['cases']),
        'center_subproblems_attempted': center_count, 'models': len(result['models']),
        'native_started': False, 'samples_drawn': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('shapes', 'plan', 'result'):
        parser.add_argument('--'+name+'-ref', required=True)
        parser.add_argument('--'+name+'-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binding = lambda name: {'ref': getattr(args, name+'_ref'), 'sha256': getattr(args, name+'_sha256')}
    print(json.dumps(build(args.output, binding('shapes'), binding('plan'), binding('result')), allow_nan=False))


if __name__ == '__main__':
    main()
