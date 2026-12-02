"""Score sealed baseline/direct-native estimates on identical ADC observations.

Previously inspected inputs and explicitly declared fresh holdouts have distinct
provenance. Neither establishes calibrated nominal 95% confidence. Truth is read
only after check_seal passes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import numpy as np

import gegi_blind_position as B
import gegi_blind_uncertainty_score as U
import gegi_event_store as storage
import scenario_workflow as W


SEAL_KIND = 'gegi_direct_native_validation_seal_v1'
SEAL_STATUS = 'sealed_all_initial_modes_processed'


def bound(binding):
    path = W.ROOT/binding['ref']
    W.require(path.is_file() and W.sha(path) == binding['sha256'], f'Sealed input changed: {binding["ref"]}')
    return path


def check_seal(source, fit_name='direct-native-fits', baseline_name='frozen-blind-fits', seal_path=None):
    """Check completion, original IDs, every mode and exact ADC bytes; no truth reads."""
    source = Path(source)
    W.require(all(Path(name).name == name for name in (fit_name, baseline_name)) and fit_name != baseline_name,
              'Use distinct plain new and baseline fit names')
    seal_path = Path(seal_path) if seal_path else source/(fit_name+'-COMPLETE.json')
    W.require(seal_path.is_file(), 'Wait for the complete direct-native seal before scoring')
    seal = W.read(seal_path)
    W.require(seal['kind'] == SEAL_KIND and seal['status'] == SEAL_STATUS and
              seal['completed_modes'] == seal['expected_initial_modes'] and
              seal['aggregated_rows'] == len(seal['expected_observation_ids']),
              'All initial modes and aggregated observations must be sealed before scoring')
    for name in ('observations.json.gz', 'adc-windows.npz', baseline_name+'.json.gz'):
        path = bound(seal['input_binding'][name])
        W.require(path.resolve() == (source/name).resolve(), 'Use the retained original ADC and initial-mode files')
    observed = B.read_gzip(source/'observations.json.gz')['observations']
    baseline = B.read_gzip(source/(baseline_name+'.json.gz'))
    expected_ids = [row['observation_id'] for row in observed]
    W.require(len(set(expected_ids)) == len(expected_ids) and expected_ids == seal['expected_observation_ids'] and
              [row['observation_id'] for row in baseline['fits']] == expected_ids,
              'Initial fits and sealed output must preserve every measured observation in original order')
    expected_modes = [(row['observation_id'], index) for row in baseline['fits']
                      for index in range(len(row['alternatives']))]
    W.require(len(expected_modes) == seal['expected_initial_modes'], 'The seal dropped or added an initial local mode')
    modes_path = bound(seal['mode_results'])
    mode_payload = B.read_gzip(modes_path)
    mode_rows = mode_payload['fits']
    W.require(mode_payload['native_run_sha256'] == seal['native_run']['sha256'],
              'Local mode results belong to a different native run')
    census = seal['mode_census']
    keys = lambda rows: [(row['observation_id'], row['initial_mode_index']) for row in rows]
    W.require(keys(mode_rows) == expected_modes and keys(census) == expected_modes and
              len(mode_rows) == seal['completed_modes'], 'Every original local mode must be processed exactly once')
    W.require(sum(not row['alternatives'] for row in mode_rows) == seal['unavailable_mode_count'],
              'Unavailable native modes must remain in the sealed census')
    for row, entry in zip(mode_rows, census, strict=True):
        W.require(entry['completion_status'] == row['status'] and
                  entry['completion_sha256'] == storage.sha(storage.encoded(row)),
                  'A sealed local-mode status or completion digest differs')
    native_run = bound(seal['native_run'])
    for ref, digest in seal['producer_sha256'].items():
        W.require(W.sha(W.ROOT/ref) == digest, f'Sealed native producer changed: {ref}')
    fits_path = source/(fit_name+'.json.gz')
    W.require(fits_path.is_file() and W.sha(fits_path) == seal['fits_sha256'], 'Aggregated native fits differ from the seal')
    fitted = B.read_gzip(fits_path)
    W.require(fitted['mode_results'] == seal['mode_results'] and fitted['native_run'] == seal['native_run'] and
              fitted['input_sha256'] == {name: binding['sha256'] for name, binding in seal['input_binding'].items()},
              'Aggregated fits identify different measured inputs or native-mode evidence')
    W.require([row['observation_id'] for row in fitted['fits']] == expected_ids and
              len(fitted['fits']) == seal['aggregated_rows'] and
              fitted['status_counts'] == dict(Counter(row['status'] for row in fitted['fits'])),
              'Keep every aggregated observation, including unknown and ambiguous results')
    with np.load(source/'adc-windows.npz', allow_pickle=False) as windows:
        W.require(set(windows.files) == {str(row['observation_id']) for row in observed if row['status'] == 'measured'},
                  'Original measured ADC window census differs')
        for old, new in zip(baseline['fits'], fitted['fits'], strict=True):
            oid = new['observation_id']
            W.require(new['original_status'] == old['status'], 'An original fit status changed during aggregation')
            identity = new['source_adc_identity']
            W.require(identity['file_binding'] == seal['input_binding']['adc-windows.npz'],
                      'A native fit uses a different ADC acquisition')
            volts = windows[str(oid)]*B.digital._LSB_V
            W.require(storage.sha(np.asarray(volts, dtype='<f8', order='C')) == identity['voltage_window_sha256'],
                      f'Observation {oid} uses different decoded ADC samples')
    return dict(source=source, seal=seal, seal_path=seal_path, fits_path=fits_path,
                fitted=fitted, baseline=baseline, mode_rows=mode_rows, native_run=native_run,
                expected_ids=expected_ids, expected_modes=expected_modes)


def covariance_summary(record):
    keys = ('total_observations', 'fit_status_counts', 'qualified_single_mode_covariance_observations',
            'qualified_by_case_class', 'joint_position_inside_nominal_95', 'joint_xyz_energy_onset_inside_nominal_95',
            'conditional_site_marginals', 'site_marginals_inside_nominal_95')
    return {key: record[key] for key in keys}


def dataset_provenance(source, adc_complete, origin):
    if origin == 'reused_inputs':
        return dict(origin=origin, scope='Previously inspected physical positions are reused; this is not a new independent holdout.')
    W.require(origin == 'predeclared_holdout', 'Declare reused inputs or a predeclared holdout')
    plan_path = Path(source)/'plan.json'
    W.require(W.sha(plan_path) == adc_complete.get('generation_plan_sha256'),
              'Fresh holdout ADCs must bind the predeclared generation plan')
    plan = W.read(plan_path)
    specification = plan.get('position_spec_binding')
    W.require(specification is not None, 'Fresh holdouts require their original position declaration')
    spec = W.read(bound(specification))
    W.require(spec.get('kind') == 'gegi_fresh_independent_position_spec_v1' and spec['points'] == plan['points'] and
              spec['ADC_noise_seed_base'] == plan['noise_seed_base'] and spec['ADC_phases_ns'] == plan['phases_ns'] and
              spec['ADC_onset_ns'] == plan['onset_ns'], 'Fresh position or noise declarations differ')
    estimators = ('gegi_blind_position.py', 'gegi_native_forward_refinement.py', 'gegi_native_local_fit.py')
    for name in estimators:
        digest = W.sha(W.ROOT/'tools'/name)
        W.require(plan['internal_estimator_sha256'].get(name) == spec['frozen_source_sha256'].get('tools/'+name) == digest,
                  'The estimator changed after fresh positions were declared; report reused inputs instead')
    for ref, digest in spec['frozen_banks'].items():
        W.require(W.sha(W.ROOT/ref) == digest, 'A frozen training bank changed')
    return dict(origin=origin, generation_plan_sha256=W.sha(plan_path), position_specification=specification,
        position_seed=spec['position_seed'], noise_seed_base=plan['noise_seed_base'],
        declared_optimizer_settings=spec['native_local_config'],
        frozen_estimator_sha256=plan['internal_estimator_sha256'], frozen_training_banks=spec['frozen_banks'],
        scope='Predeclared fresh physical positions with unchanged estimators and training banks. Baseline/direct '
              'estimates use the same new ADCs; repeated phases and combinations are not independent physical positions.')


def run(source, *, fit_name='direct-native-fits', baseline_name='frozen-blind-fits', seal_path=None, output=None,
        dataset_origin='reused_inputs'):
    ready = check_seal(source, fit_name, baseline_name, seal_path)
    source = ready['source']
    output = Path(output) if output else source/(fit_name+'-score.json')
    acceptance_path, uncertainty_path = [source/(fit_name+suffix) for suffix in
                                        ('-acceptance.json', '-uncertainty-score.json')]
    W.require(not any(path.exists() for path in (output, acceptance_path, uncertainty_path)),
              'Preserve existing score artifacts; use the sealed completed receipt if already scored')
    # This is the first truth access. Native fitting, mode ranking and all checks
    # above are completed without consulting the scoring-only inputs.
    truth_sha = W.sha(source/'truth-score-only.json')
    adc_complete = W.read(source/'adc-complete.json')
    W.require(truth_sha == adc_complete['artifacts']['truth-score-only.json'], 'The original scoring truth changed')
    provenance = dataset_provenance(source, adc_complete, dataset_origin)
    old_acceptance_path = source/(baseline_name+'-acceptance.json')
    old_uncertainty_path = source/(baseline_name+'-uncertainty-score.json')
    old_acceptance, old_uncertainty = map(W.read, (old_acceptance_path, old_uncertainty_path))
    baseline_sha = W.sha(source/(baseline_name+'.json.gz'))
    W.require(old_acceptance['fit_sha256'] == old_uncertainty['fit_sha256'] == baseline_sha and
              old_acceptance['truth_sha256'] == truth_sha and
              [row['observation_id'] for row in old_acceptance['records']] == ready['expected_ids'],
              'Reuse only the exact original fit/truth score evidence')
    B.score_controls(source, fit_name)
    U.score(source, fit_name)
    acceptance, uncertainty = map(W.read, (acceptance_path, uncertainty_path))
    W.require([row['observation_id'] for row in acceptance['records']] == ready['expected_ids'] and
              [row['observation_id'] for row in uncertainty['records']] == ready['expected_ids'],
              'Scoring omitted an unknown, ambiguous or fitted observation')
    transitions = defaultdict(list)
    records = []
    for old, new in zip(ready['baseline']['fits'], ready['fitted']['fits'], strict=True):
        transitions[old['status'], new['status']].append(new['observation_id'])
        records.append(dict(observation_id=new['observation_id'], original_status=old['status'], status=new['status'],
            current_response_status=new.get('current_response_status'), optimization_status=new.get('optimization_status'),
            stop_reason=new.get('stop_reason'), retained_modes=len(new['alternatives'])))
    old_positions = {row['native_event_id']: row for row in old_acceptance['by_independent_position']}
    old_cov = {row['native_event_id']: row for row in old_uncertainty['by_independent_native_position']}
    new_cov = {row['native_event_id']: row for row in uncertainty['by_independent_native_position']}
    by_position = []
    for row in acceptance['by_independent_position']:
        eid = row['native_event_id']
        W.require(eid in old_positions, 'The physical-position scoring groups changed')
        by_position.append(dict(native_event_id=eid, original=old_positions[eid], current=row,
            original_conditional_covariance=old_cov.get(eid), current_conditional_covariance=new_cov.get(eid)))
    W.require(len(by_position) == acceptance['independent_native_positions'] == old_acceptance['independent_native_positions'],
              'The same physical-position groups must be retained')
    mode_optimization = Counter(row.get('optimization_status', 'not_reported') for row in ready['mode_rows'])
    mode_stops = Counter(row.get('stop_reason', 'not_reported') for row in ready['mode_rows'])
    result = dict(kind='gegi_same_adc_direct_native_repair_score_v1',
        dataset_provenance=provenance,
        requested_observations=len(ready['expected_ids']), processed_initial_modes=len(ready['expected_modes']),
        unavailable_initial_modes=ready['seal']['unavailable_mode_count'],
        independent_physical_positions=acceptance['independent_native_positions'],
        original_status_counts=ready['baseline']['status_counts'], current_status_counts=ready['fitted']['status_counts'],
        same_id_status_matrix=[dict(original_status=a, status=b, observations=len(ids), observation_ids=ids)
            for (a, b), ids in sorted(transitions.items())], records=records,
        original_error_summary={key: old_acceptance[key] for key in
            ('scored_site_observations', 'bias_xyz_mm', 'rms_3d_error_mm', 'radial_error_quantiles_mm', 'by_case_class')},
        current_error_summary={key: acceptance[key] for key in
            ('scored_site_observations', 'bias_xyz_mm', 'rms_3d_error_mm', 'radial_error_quantiles_mm', 'by_case_class')},
        by_reused_physical_position=by_position,
        original_conditional_covariance=covariance_summary(old_uncertainty),
        current_conditional_covariance=covariance_summary(uncertainty),
        all_initial_mode_optimization_status_counts=dict(mode_optimization),
        all_initial_mode_stop_reason_counts=dict(mode_stops),
        aggregated_optimization_status_counts=dict(Counter(row.get('optimization_status', 'not_reported')
                                                         for row in ready['fitted']['fits'])),
        input_sha256=dict(seal=W.sha(ready['seal_path']), fitted=W.sha(ready['fits_path']), baseline=baseline_sha,
            truth=truth_sha, original_acceptance=W.sha(old_acceptance_path), original_uncertainty=W.sha(old_uncertainty_path),
            new_acceptance=W.sha(acceptance_path), new_uncertainty=W.sha(uncertainty_path)),
        source_sha256={Path(path).name: W.sha(path) for path in (__file__, B.__file__, U.__file__)},
        uncertainty_qualification='unqualified_position_uncertainty',
        scope=provenance['scope']+' This compares baseline and direct-native estimates on identical ADCs. All original '
              'IDs, unknown/ambiguous states and initial local modes are retained. Existing frozen scorers match sites '
              'after fitting; truth never selects modes or source locations. Nominal covariance containment is conditional, '
              'not calibrated 95% confidence, independent-binomial coverage or experimental resolution.')
    with output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--fit-name', default='direct-native-fits')
    parser.add_argument('--baseline-name', default='frozen-blind-fits')
    parser.add_argument('--seal', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--dataset-origin', choices=('reused_inputs', 'predeclared_holdout'), default='reused_inputs')
    args = parser.parse_args()
    result = run(args.source, fit_name=args.fit_name, baseline_name=args.baseline_name, seal_path=args.seal,
                 output=args.output, dataset_origin=args.dataset_origin)
    print(json.dumps({key: result[key] for key in ('requested_observations', 'processed_initial_modes',
        'original_status_counts', 'current_status_counts', 'current_error_summary', 'current_conditional_covariance')}, allow_nan=False))


if __name__ == '__main__':
    main()
