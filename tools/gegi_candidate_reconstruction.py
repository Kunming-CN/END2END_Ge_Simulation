"""One original candidate's measured-ADC reconstruction and portable derivative.

The acquisition is read-only. Preparation and finalization use the existing
scientific Python; native refinement uses the existing local native worker.
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

import gegi_candidate_storage as storage
import scenario_workflow as W

KIND = 'gegi_candidate_interaction_reconstruction_v1'
SOURCES = '.local/gegi-saved-inputs/reconstruction-sources.json'
SOURCE_KIND = 'gegi_candidate_reconstruction_sources_v1'
RESULT = 'reconstruction.json'
OUTPUTS = '.local/gegi-candidate-reconstruction'


def sources(root):
    path = W.safe_path(root, SOURCES)
    if not path.is_file():
        return {'kind': SOURCE_KIND, 'sources': [], 'direct_grid_refs': []}
    value = W.read(path)
    W.require(value.get('kind') == SOURCE_KIND and type(value.get('sources')) is list and
              type(value.get('direct_grid_refs', [])) is list, 'Inspect the saved reconstruction input index.')
    return value


def calibrations(root, centers, digest=None):
    """Discover portable center/direct pairs without loading the waveform lattice."""
    digest = digest or W.sha
    refs = list(sources(root).get('direct_grid_refs', []))
    directory = W.safe_path(root, '.local/gegi-saved-inputs/direct-calibrations')
    if directory.is_dir():
        refs += [p.relative_to(root).as_posix() for p in sorted(directory.glob('*.npz'))]
    center_hashes = {digest(W.safe_path(root, row['ref'])): row for row in centers}
    result = []
    for ref in dict.fromkeys(refs):
        path = W.safe_path(root, ref)
        with np.load(path, allow_pickle=False) as archive:
            manifest = json.loads(archive['manifest_utf8'].tobytes())
        center = center_hashes.get(manifest.get('center_calibration', {}).get('archive_sha256'))
        if manifest.get('kind') != 'gegi_direct_position_calibration_v1' or center is None:
            continue
        result.append({'id': W.digest({'candidate_reconstruction_calibration': [center['ref'], ref]}),
                       'label': center['ref'] + ' + ' + path.name,
                       'center_ref': center['ref'], 'direct_ref': ref, 'cells': manifest['cells']})
    return result


def read_gzip(path):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return json.load(stream)


def inputs(run, center, direct, digest=None):
    digest = digest or W.sha
    return {'acquisition': digest(run/'candidate-acquisition.json'),
            'candidate_archive': digest(run/storage.ARCHIVE_NAME),
            'center_calibration': digest(center), 'direct_grid': digest(direct)}


def _saved(root, recipe, observed):
    """Only sealed, byte-matched original-ID fits may enter the normal route."""
    for entry in sources(root)['sources']:
        blind_path = W.safe_path(root, entry['blind_fit_ref'])
        initial = read_gzip(blind_path)
        if (initial.get('kind') != 'gegi_saved_candidate_blind_position_fit_v1' or
                initial.get('input_sha256') != recipe['input_sha256'] or
                initial['observation']['original_trigger_id'] != recipe['trigger_id']):
            continue
        W.require(initial['observation'] == observed,
                  'Saved fitting observation differs from the original candidate ADC or measurements.')
        native_ref = entry.get('native_root_ref')
        if native_ref is None:
            return initial, None
        native = W.safe_path(root, native_ref)
        complete = W.read(native/'COMPLETE.json')
        path = native/'native-local-fits.json.gz'
        W.require(complete['fits_sha256'] == W.sha(path) and
                  complete['plan_sha256'] == W.sha(native/'plan.json') and
                  complete['native_run_sha256'] == W.sha(native/'RUN_COMPLETE.json'),
                  'Saved native fit completion seal changed.')
        payload = read_gzip(path)
        W.require(payload['plan_sha256'] == complete['plan_sha256'] and
                  payload['native_run_sha256'] == complete['native_run_sha256'],
                  'Saved native fit differs from its sealed plan and response.')
        rows = [row for row in payload['fits'] if row.get('original_trigger_id') == recipe['trigger_id']]
        W.require(len(rows) == 1, 'The saved native fit must contain one aggregated result for the original ID.')
        fit = rows[0]
        adc = fit['source_adc_identity']
        binding = adc['input_binding']
        W.require(adc['archive_adc_sha256'] == observed['archive_adc_sha256'] and
                  adc['voltage_window_sha256'] == observed['adc_window_volts_sha256'] and
                  all(binding[key]['sha256'] == digest for key, digest in recipe['input_sha256'].items()) and
                  binding['initial_candidate_fit']['sha256'] == W.sha(blind_path),
                  'Saved native fit belongs to a different acquisition, ADC, calibration or initial mode.')
        interface = None
        if entry.get('position_interface_ref'):
            interface_path = W.safe_path(root, entry['position_interface_ref'])
            saved_interface = W.read(interface_path)
            W.require(saved_interface['kind'] == 'gegi_native_local_position_interface_v1' and
                      saved_interface['input_sha256']['native_local_fits'] == W.sha(path) and
                      saved_interface['input_sha256']['complete'] == W.sha(native/'COMPLETE.json'),
                      'Saved position interface belongs to different final fitted parameters.')
            cases = [row for row in saved_interface['cases']
                     if row.get('original_trigger_id') == recipe['trigger_id']]
            W.require(len(cases) == 1 and cases[0]['voltage_window_sha256'] == observed['adc_window_volts_sha256'],
                      'Saved position interface original ADC identity differs.')
            interface = {**saved_interface, 'cases': cases}
        return initial, {'fit': fit, 'position_interface': interface,
                         'bindings': {'blind_fit_sha256': W.sha(blind_path), 'native_fit_sha256': W.sha(path),
                                      'native_complete_sha256': W.sha(native/'COMPLETE.json')}}
    return None, None


def position_interface(fit, observed):
    """Use the accepted joint-position measure; source geometry is a later action."""
    import gegi_position_measure as measure
    distribution = measure.joint_measure(fit['alternatives'], fit['status'])
    alternatives = []
    for index, alt in enumerate(fit['alternatives']):
        n = len(alt['positions_mm'])
        alternatives.append({'alternative_index': index, 'weight': alt['weight'],
            'coordinate_order': [f'site{site}_{axis}_mm' for site in range(n) for axis in 'xyz'],
            'position_covariance_mm2': alt.get('position_covariance_mm2'),
            'node_count': sum(node['alternative_index'] == index for node in distribution['nodes'])})
    two_site = bool(fit['alternatives']) and all(len(a['positions_mm']) == 2 for a in fit['alternatives'])
    orders = [{'site_index_order': order, 'diagnostic_prior': .5,
               'represented_geometry_mass': None, 'unknown_geometry_mass': None,
               'total_mass': 1., 'geometry_status': 'not_evaluated',
               'position_nodes': len(distribution['nodes'])} for order in ([0, 1], [1, 0])] if two_site else []
    row = {'case_id': f"trigger-{observed['original_trigger_id']}",
           'observation_id': observed['original_trigger_id'], 'original_trigger_id': observed['original_trigger_id'],
           'status': fit['status'], 'position_fit_state': measure.fit_state(fit),
           'source_adc_identity_exact': True, 'voltage_window_sha256': observed['adc_window_volts_sha256'],
           'integration_mode': distribution['integration_mode'],
           'conditional_represented_mass': distribution['represented_mass'],
           'conditional_unknown_mass': distribution['unknown_mass'], 'joint_total_mass': distribution['total_mass'],
           'alternatives': alternatives, 'orders': orders, 'source_response_evaluated': False,
           'uncertainty_qualification': 'unqualified_position_uncertainty'}
    return {'kind': 'gegi_native_local_position_interface_v1', 'cases': [row],
            'scope': 'Joint conditional position measure; both two-site photon orders are retained. Source geometry and source likelihood have not been evaluated. Local covariance is not calibrated uncertainty.'}


def _seal(output, recipe, observed, fit, method, *, interface=None, reused=False, bindings=None, provenance=None):
    result = {'kind': KIND, 'status': fit['status'], 'original_trigger_id': recipe['trigger_id'],
        'input_sha256': recipe['input_sha256'], 'observation': observed, 'fit': fit,
        'position_interface': interface or position_interface(fit, observed), 'method': method,
        'reused_saved_fit': reused, 'bindings': bindings or {}, 'provenance': provenance or {},
        'units': {'positions': 'mm', 'energies': 'keV', 'onset_relative_to_trigger': 'ns'},
        'scope': 'Measured all34 electrode ADC reconstruction. Original identities, alternatives and unknown states retained; no truth inputs or source-location estimate.'}
    W.write(output/RESULT, result)
    W.write(output/'COMPLETE.json', {'kind': KIND, 'status': 'completed',
        'original_trigger_id': recipe['trigger_id'], 'input_sha256': recipe['input_sha256'],
        'result_sha256': W.sha(output/RESULT)})
    return result


def completed(output, recipe):
    output = Path(output)
    if not (output/'COMPLETE.json').is_file():
        return None
    seal = W.read(output/'COMPLETE.json')
    W.require(seal.get('kind') == KIND and seal['input_sha256'] == recipe['input_sha256'] and
              seal['original_trigger_id'] == recipe['trigger_id'] and W.sha(output/RESULT) == seal['result_sha256'],
              'Saved interaction reconstruction changed. Preserve the derivative for inspection.')
    return W.read(output/RESULT)


def prepare(output):
    output = Path(output).resolve(); recipe = W.read(output/'request.json')
    if completed(output, recipe):
        return {'status': 'completed'}
    run, center, direct = (W.safe_path(W.ROOT, recipe[key]) for key in ('run_ref', 'center_ref', 'direct_ref'))
    W.require(inputs(run, center, direct) == recipe['input_sha256'], 'Opened acquisition or calibration changed.')
    record = storage.load_candidate(run/storage.ARCHIVE_NAME, recipe['trigger_id'])
    if record['decision'] != 'candidate':
        observed = {'original_trigger_id': recipe['trigger_id'], 'status': 'not_retained_rejected_rise',
            'measured_energy_keV': record['summary']['energy_keV'], 'all_contact_ids': list(range(1, 35)),
            'adc_window_status': 'not_retained', 'retention_decision': record['decision'],
            'retention_reason': record['reason'], 'adc_window_volts_sha256': None,
            'summary': record['summary']}
        _seal(output, recipe, observed, {'status': observed['status'], 'alternatives': []}, 'unavailable',
              provenance={'source_census': W.read(run/'candidate-acquisition.json').get('source', {}),
                          'storage_counts': W.read(run/'candidate-acquisition.json')['storage_counts']})
        return {'status': 'completed'}
    import gegi_candidate_blind_fit as candidate
    with np.load(center, allow_pickle=False) as archive:
        manifest = json.loads(archive['manifest_utf8'].tobytes())
    observed, volts, provenance = candidate.observation(run, recipe['trigger_id'], manifest)
    initial, native = _saved(W.ROOT, recipe, observed)
    if native:
        _seal(output, recipe, observed, native['fit'], 'native_refined', interface=native['position_interface'],
              reused=True, bindings=native['bindings'], provenance=provenance)
        return {'status': 'completed'}
    blind_output = output/'blind'
    fit_path = blind_output/f"trigger-{recipe['trigger_id']}-blind-fit.json.gz"
    if initial is not None:
        blind_output.mkdir(exist_ok=True)
        if not fit_path.exists():
            candidate.blind.write_gzip(fit_path, initial)
    elif not fit_path.exists():
        # An all-missing lateral lattice is not a requirement to generate a
        # dense new calibration. Use every measured legal matching's center
        # initialization, then let the existing exact-native fitter move XYZ.
        # A center seed is explicitly not a fitted native result.
        with np.load(direct, allow_pickle=False) as archive:
            direct_manifest = json.loads(archive['manifest_utf8'].tobytes())
        cells = {tuple(cell) for cell in direct_manifest['cells']}
        hypotheses = (candidate.blind.measured_hypotheses(observed['measured_collectors'])
                      if observed['status'] == 'measured' else [])
        center_initialization = bool(hypotheses) and all(
            any(cell not in cells for cell in matching) for matching, _ in hypotheses)
        if center_initialization:
            import gegi_center_native_seed as seed
            seed.run(run, recipe['trigger_id'], center, direct, blind_output)
        else:
            candidate.run(run, recipe['trigger_id'], center, direct, blind_output)
    initial = read_gzip(fit_path)
    W.require(initial['input_sha256'] == recipe['input_sha256'] and initial['observation'] == observed,
              'Saved initial reconstruction no longer matches this original candidate.')
    # Preserve every unsupported observation and all frozen local alternatives.
    if not initial['fit']['alternatives']:
        _seal(output, recipe, observed, initial['fit'], 'unavailable', provenance=provenance)
        return {'status': 'completed'}
    import gegi_native_local_fit as local
    native_output = output/'native'
    if not (native_output/'plan.json').is_file():
        local.prepare_candidate(native_output, run, fit_path, center, direct)
    return {'status': 'native_pending'}


def finalize(output):
    import gegi_native_local_fit as local
    output = Path(output).resolve(); recipe = W.read(output/'request.json')
    if completed(output, recipe):
        return {'status': 'completed'}
    native = output/'native'; local.finalize(native)
    initial = read_gzip(output/'blind'/f"trigger-{recipe['trigger_id']}-blind-fit.json.gz")
    payload = read_gzip(native/'native-local-fits.json.gz')
    rows = [row for row in payload['fits'] if row.get('original_trigger_id') == recipe['trigger_id']]
    W.require(len(rows) == 1, 'Native refinement must retain one aggregated result for the original trigger.')
    _seal(output, recipe, initial['observation'], rows[0], 'native_refined', provenance=initial['provenance'],
          bindings={'native_fit_sha256': W.sha(native/'native-local-fits.json.gz'),
                    'native_complete_sha256': W.sha(native/'COMPLETE.json')})
    return {'status': 'completed'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'native', 'finalize'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.stage == 'native':
        import gegi_native_local_fit as local
        local.run(args.output/'native')
        result = {'status': 'native_completed'}
    else:
        result = prepare(args.output) if args.stage == 'prepare' else finalize(args.output)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
