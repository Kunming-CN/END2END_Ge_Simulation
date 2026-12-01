"""Fit saved normal-acquisition all34 ADC candidates without truth inputs."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import time

import numpy as np

import gegi_blind_position as blind
import gegi_candidate_imaging as imaging
import gegi_candidate_shared_topology as topology
import gegi_candidate_storage as storage
import gegi_direct_position_calibration as direct
import gegi_dual_source as dual
import gegi_joint_two_site as joint
from gegi_resource_monitor import Monitor
import scenario_workflow as W

KIND = 'gegi_saved_candidate_blind_position_fit_v1'


def observation(run, trigger_id, manifest):
    """Read only acquisition provenance, original measured scalars and ADC."""
    run = Path(run).resolve(); report_path = run / 'candidate-acquisition.json'
    report_sha = W.sha(report_path); report = W.read(report_path)
    W.require(type(trigger_id) is int and trigger_id > 0, 'Select an original positive trigger ID.')
    W.require(report.get('kind') == 'gegi_candidate_acquisition_v1' and report.get('status') == 'completed' and
              report.get('verification', {}).get('status') == 'verified_exact',
              'Select a completed, exactly verified saved candidate acquisition.')
    database = W.safe_path(run, storage.ARCHIVE_NAME); database_sha = W.sha(database)
    W.require(database_sha == report['artifacts'][storage.ARCHIVE_NAME]['sha256'], 'Completed candidate archive changed.')
    summary = storage.store_summary(database)
    W.require(summary['status'] == 'completed' and summary['metadata']['identity'] == report['identity'] and
              all(summary['completion'][key] == value for key, value in report['storage_counts'].items()),
              'Completed acquisition and retained candidate census differ.')
    request, chain = imaging._request_chain(run, report)
    with closing(storage._open_readonly(database)) as db:
        state = imaging._checkpoint(db, report['identity'])
        binding = db.execute('SELECT adc_sha256, record_sha256 FROM triggers WHERE trigger_id=?', (trigger_id,)).fetchone()
    W.require(binding is not None, 'Original trigger is absent from the acquisition.')
    admitted = imaging._admit_calibration(request, manifest, state['channels'])
    W.require(state.get('execution_provenance') == report.get('execution_provenance'), 'Final execution provenance changed.')
    record = storage.load_candidate(database, trigger_id)
    W.require(record['trigger_id'] == trigger_id and record['decision'] == 'candidate',
              'Select an original retained candidate; rejected rises have no fabricated ADC.')
    volts, window_status = imaging.voltage_window(record, report['excluded_intervals_ns'])
    card = record['card']; collectors = topology.shared_collectors(card, record['readout'], dual._strip_neighbors(state['channels']))
    by_id = {row['contact_id']: row for row in record['readout']['channels']}
    measured = [{'contact_id': row['contact_id'], 'slow_energy_keV': row['slow_energy_keV'],
                 'flags': by_id[row['contact_id']]['flags']} for row in collectors]
    energy_qualified = (card['energy_keV'] is not None and not card['guard_contact_ids'] and
                        all(row['slow_energy_keV'] is not None and np.isfinite(row['slow_energy_keV']) and
                            row['slow_energy_keV'] >= 5. for row in measured))
    status = 'measured' if window_status == 'captured' and energy_qualified else (
        'unknown_' + window_status if window_status != 'captured' else 'unknown_unqualified_strip_energy')
    observed = {'original_trigger_id': trigger_id, 'trigger_time_ns': record['trigger_time_ns'],
                'status': status, 'adc_window_status': window_status,
                'measured_collectors': measured, 'measured_energy_keV': card['energy_keV'],
                'x_collecting_strips': card['x_collecting_strips'], 'y_collecting_strips': card['y_collecting_strips'],
                'readout_flags': record['readout']['flags'], 'card_flags': card['flags'],
                'event_energy_flags': card['event_energy_flags'],
                'archive_adc_sha256': binding[0], 'archive_record_sha256': binding[1],
                'diagnostic_input_group_ordinals': record['identities'],
                'adc_window_volts_sha256': None if volts is None else storage._digest(np.asarray(volts, dtype='<f8', order='C').tobytes()),
                'sample_time_from_trigger_ns': joint.SAMPLE_NS.tolist(), 'all_contact_ids': list(joint.digital.CONTACT_IDS)}
    provenance = {'acquisition_sha256': report_sha, 'candidate_archive_sha256': database_sha,
                  'native_request_chain': chain, 'calibration_admission': admitted,
                  'source_census': report['source'], 'readout_counts': report['counts'],
                  'storage_counts': report['storage_counts'], 'excluded_intervals_ns': report['excluded_intervals_ns']}
    return observed, volts, provenance


def run(run_path, trigger_id, center_path, direct_path, output):
    """Retain every frozen fitter alternative and unknown status for one trigger."""
    started = time.perf_counter()
    run_path, center_path, direct_path, output = (Path(path).resolve() for path in
                                                (run_path, center_path, direct_path, output))
    W.require(output.is_relative_to(W.ROOT / '.local') and output != W.ROOT / '.local',
              'Use a project-local result directory.')
    output.mkdir(parents=True, exist_ok=True)
    path = output / f'trigger-{trigger_id}-blind-fit.json.gz'
    W.require(not path.exists(), 'Retain the original fit receipt; choose a fresh output directory.')
    input_sha = {'acquisition': W.sha(run_path / 'candidate-acquisition.json'),
                 'candidate_archive': W.sha(run_path / storage.ARCHIVE_NAME),
                 'center_calibration': W.sha(center_path), 'direct_grid': W.sha(direct_path)}
    with Monitor(output) as monitor:
        manifest, templates, bank = direct.load(center_path, direct_path)
        observed, volts, provenance = observation(run_path, trigger_id, manifest)
        fit = blind.fit_observation(volts, observed['measured_collectors'], templates) if observed['status'] == 'measured' else {
            'status': observed['status'], 'alternatives': []}
        monitor.sample()
    W.require(input_sha == {'acquisition': W.sha(run_path / 'candidate-acquisition.json'),
                           'candidate_archive': W.sha(run_path / storage.ARCHIVE_NAME),
                           'center_calibration': W.sha(center_path), 'direct_grid': W.sha(direct_path)},
              'Saved acquisition or calibration changed during the fit.')
    result = {'kind': KIND, 'status': fit['status'], 'observation': observed, 'fit': fit,
              'input_sha256': input_sha, 'provenance': provenance,
              'direct_grid': {'cells': bank['cells'], 'axes': bank['axes'],
                              'native_response_identity': bank['native_response_identity'],
                              'training_inputs_sha256': bank['training_inputs_sha256']},
              'source_sha256': {path.name: W.sha(path) for path in
                                (Path(__file__), Path(direct.__file__), Path(blind.__file__))},
              'elapsed_seconds': time.perf_counter() - started,
              'scope': 'Saved normal-acquisition candidate; all34 ADC, free interaction XYZ/energy/common onset. No truth input, source-location fit or experimental validation.',
              'uncertainty_scope': 'Local joint covariance is conditional sensitivity only. Frozen independent-position controls show uncalibrated coverage; discrete modes and model incompatibility remain explicit.'}
    blind.write_gzip(path, result)
    W.write(output / 'blind-fit-resources.json', monitor.data)
    receipt = {'kind': KIND, 'status': result['status'], 'original_trigger_id': trigger_id,
               'fit_path': path.relative_to(W.ROOT).as_posix(), 'fit_sha256': W.sha(path),
               'input_sha256': input_sha, 'elapsed_seconds': result['elapsed_seconds'],
               'alternative_count': len(fit['alternatives']),
               'best_fit': fit['alternatives'][0] if fit['alternatives'] else None}
    W.write(output / 'COMPLETE.json', receipt)
    return {key: value for key, value in receipt.items() if key != 'best_fit'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--trigger-id', type=int, required=True)
    parser.add_argument('--center-calibration', type=Path, required=True)
    parser.add_argument('--direct-grid', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.run, args.trigger_id, args.center_calibration, args.direct_grid, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
