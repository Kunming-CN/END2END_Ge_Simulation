"""Plan a source study from current sealed candidate fits; never draw histories."""
from __future__ import annotations

import copy
from contextlib import closing
from hashlib import sha256
import math
from pathlib import Path
import re
import sqlite3

import scenario_workflow as W

PROFILE_KIND = 'gegi_source_model_input_profile_v1'
PROFILE_ROOT = '.local/gegi-saved-inputs/source-models'
OUTPUTS = '.local/gegi-source-studies'
EXPERIMENT_KIND = 'gegi_candidate_latent_integral_experiment_v1'
MULTIMODE_FIT_KIND = 'gegi_multimode_native_fit_v1'
MULTIMODE_PROPOSAL_KIND = 'gegi_multimode_latent_proposal_v1'
MULTIMODE_MASSES = 'uniform_distinct_native_clusters_v1'
PHYSICAL_FIELDS = ('physical_inputs', 'incident_lines_keV', 'line_masses', 'branches',
                   'first_interaction_onset_prior', 'azimuth_samples')
PROPOSAL_FIELDS = ('df', 'scale_multiplier', 'permutation_masses', 'atom_proposal_config')
MODEL_LINES = {'co60_single_photon': [1173.228, 1332.492], 'cs137_single_photon': [661.657],
               'mixed_single_photon': [661.657, 1173.228, 1332.492]}


def _binding(root, path):
    return dict(ref=path.relative_to(root).as_posix(), sha256=W.sha(path))


def _profile_support(root, value):
    model=value['source_model'];physical=value['physical_model']
    if model not in MODEL_LINES or physical['incident_lines_keV']!=MODEL_LINES[model]:
        return 'unsupported','Use an explicit supported single-photon profile with its exact declared lines.'
    if model=='mixed_single_photon':
        masses=physical.get('line_masses')
        if (not isinstance(masses,list) or len(masses)!=3 or
                any(type(mass) not in (int,float) or not math.isfinite(mass) or mass<=0 for mass in masses) or
                not math.isclose(math.fsum(masses),1.,rel_tol=0.,abs_tol=1e-14) or
                value.get('weight_measure')!='explicit_relative_emitted_photon_line_weights' or
                value.get('spatial_scope')!='one_common_source_position_per_hypothesis'):
            return 'unsupported','Declare three positive normalized emitted-photon weights and one common source point per hypothesis.'
        path=W.safe_path(root,physical['physical_inputs']['kernel']['ref'])
        if not path.is_file():return 'unavailable','The exact-line single-photon mixture kernel is not installed.'
        kernel=W.read(path)
        if (kernel.get('kind')!='gegi_exact_line_photon_mixture_kernel_v1' or
                kernel.get('incident_energies_keV')!=MODEL_LINES[model] or
                [group.get('incident_keV') for group in kernel.get('incident_groups',[])]!=MODEL_LINES[model] or
                any(line in kernel.get('explicit_unrepresented_incident_energies_keV',[]) for line in MODEL_LINES[model])):
            return 'unsupported','Use the original exact 661.657/1173.228/1332.492 keV single-photon mixture kernel.'
    if model=='cs137_single_photon':
        if physical['line_masses']!=[1.]:
            return 'unsupported','The exact Cs-137 single-photon target has one 661.657 keV line with mass 1.'
        path=W.safe_path(root,physical['physical_inputs']['kernel']['ref'])
        if not path.is_file():return 'unavailable','The exact 661.657 keV native kernel is not installed.'
        kernel=W.read(path)
        if (kernel.get('kind')!='gegi_exact_cs_native_compton_kernel_v1' or
                kernel.get('incident_energies_keV')!=[661.657] or
                len(kernel.get('incident_groups',[]))!=1 or kernel['incident_groups'][0].get('incident_keV')!=661.657 or
                661.657 in kernel.get('explicit_unrepresented_incident_energies_keV',[])):
            return 'unsupported','This profile needs the exact 661.657 keV native kernel; historical 662 keV atoms are a different input.'
    return 'available',None


def profiles(root):
    root = Path(root)
    directory = W.safe_path(root, PROFILE_ROOT)
    if not directory.is_dir():
        return []
    rows = []
    for entry in sorted(directory.glob('*.json')):
        path = W.safe_path(root, entry.relative_to(root).as_posix())
        value = W.read(path)
        W.require(value.get('kind') == PROFILE_KIND, 'Choose a pure physical source-model profile: ' + path.name)
        binding = _binding(root, path)
        status,reason=_profile_support(root,value)
        rows.append(dict(id=binding['sha256'], **binding, title=value.get('title', path.stem),
            source_model=value['source_model'], scope=value.get('scope'),
            incident_lines_keV=value['physical_model']['incident_lines_keV'],
            line_masses=value['physical_model']['line_masses'],
            line_weight_basis=value.get('weight_measure'), spatial_scope=value.get('spatial_scope'),
            status=status,reason=reason,
            defaults=dict(batch_size=32)))
    return rows


def _physical_profile(root, profile_id):
    row = next((row for row in profiles(root) if row['id'] == profile_id), None)
    W.require(row is not None, 'Choose an explicitly registered physical model profile.')
    value = W.read(W.safe_path(root, row['ref']))
    W.require(row['status']=='available',row.get('reason') or 'The physical model profile is not supported.')
    physical = {key: copy.deepcopy(value['physical_model'][key]) for key in PHYSICAL_FIELDS}
    W.require(physical['incident_lines_keV'] == MODEL_LINES[value['source_model']]
              and physical['branches'] == ['absorption', 'escape']
              and physical['first_interaction_onset_prior'] == {'bounds_ns': [-40., 20.], 'density_per_ns': 1./60.}
              and len(physical['line_masses']) == len(physical['incident_lines_keV'])
              and (value['source_model']!='cs137_single_photon' or physical['line_masses']==[1.])
              and all(type(mass) in (int, float) and math.isfinite(mass) and mass > 0 for mass in physical['line_masses'])
              and math.isclose(math.fsum(physical['line_masses']), 1., rel_tol=0., abs_tol=1e-14)
              and type(physical['azimuth_samples']) is int and physical['azimuth_samples'] > 0,
              'The profile must declare the existing complete line/branch physical target and onset prior.')
    bindings = physical['physical_inputs']
    if value['source_model']=='mixed_single_photon':
        from gegi_photon_input_mixture import validate_profile
        validate_profile(root,value)
    else:
        for key in ('geometry', 'grid', 'kernel', 'normalization', 'passive_rates'):
            item = bindings[key]
            W.require(W.sha(W.safe_path(root, item['ref'])) == item['sha256'], 'A registered physical input changed: ' + item['ref'])
        for item in bindings['rate_tables']:
            W.require(W.sha(W.safe_path(root, item['ref'])) == item['sha256'], 'A registered rate table changed: ' + item['ref'])
    proposal = {key: copy.deepcopy(value.get('proposal', {})[key]) for key in PROPOSAL_FIELDS if key in value.get('proposal', {})}
    proposal.setdefault('df', 5)
    proposal.setdefault('scale_multiplier', 1.)
    proposal.setdefault('permutation_masses', [.5, .5])
    continuous = value.get('proposal', {}).get('continuous_proposal_config')
    if continuous is not None:
        proposal['continuous_proposal_config'] = {key: copy.deepcopy(continuous[key])
            for key in ('kind', 'base_mass_fraction', 'nonlinear_energy') if key in continuous}
    return row, physical, proposal


def _native_case(root, binding):
    """Locate the same sealed native result through its existing M1 provenance."""
    result_path = W.safe_path(root, binding['ref'])
    result = W.read(result_path)
    fit = result['fit']
    row = dict(original_trigger_id=binding['original_trigger_id'], fit_status=result['status'],
               result=binding, initial_mode_count=fit.get('initial_mode_count'),
               mode_outcomes=copy.deepcopy(fit.get('mode_outcomes', [])))
    alternatives = fit.get('alternatives', [])
    if result['method'] != 'native_refined':
        return row, None, 'The original M1 record has no sealed native-mode result; its unknown/unsupported state is retained.'
    roots = [result_path.parent / 'native']
    index = W.safe_path(root, '.local/gegi-saved-inputs/reconstruction-sources.json')
    if index.is_file():
        roots.extend(W.safe_path(root, item['native_root_ref']) for item in W.read(index)['sources'] if item.get('native_root_ref'))
    expected = result.get('bindings', {}).get('native_complete_sha256')
    for native in dict.fromkeys(roots):
        complete_path = native / 'COMPLETE.json'
        if not complete_path.is_file() or expected is None or W.sha(complete_path) != expected:
            continue
        complete, native_plan = W.read(complete_path), W.read(native / 'plan.json')
        W.require(complete['plan_sha256'] == W.sha(native / 'plan.json')
                  and complete['fits_sha256'] == result['bindings']['native_fit_sha256'],
                  'The current sealed native fit metadata changed.')
        identity = native_plan['native_response_identity']
        if (identity.get('max_steps') != 1001 or identity.get('drift_dt_ns') != 1.
                or identity.get('analytic_semiconductor_boundary') is not True
                or identity.get('diffusion') is not False or identity.get('self_repulsion') is not False):
            return row, None, 'This native response is not supported by the existing corrected 1000-ns collector.'
        if (native_plan.get('candidate_source') is not True
                or native_plan.get('original_trigger_id') != row['original_trigger_id']
                or complete.get('fit_status') != result['status']):
            return row, None, 'The sealed native candidate does not retain this original M1 observation/status identity.'
        clusters = fit.get('mode_clusters', [])
        retained = [cluster for cluster in fit.get('mode_clusters', []) if cluster.get('retained') is True]
        single = (result['status'] == 'fitted' and len(alternatives) == 1
            and len(alternatives[0].get('positions_mm', [])) == 2 and len(clusters) == len(retained) == 1
            and not fit.get('missing_hypotheses') and not fit.get('initial_fit_state', {}).get('missing_hypotheses')
            and not fit.get('unavailable_initial_mode_indices') and complete.get('unavailable_mode_count') == 0
            and fit.get('mode_coverage_status') == 'all_initial_modes_evaluated')
        if not single:
            import gegi_multimode_latent_proposal as multimode
            measured = dict(kind=MULTIMODE_FIT_KIND, complete=_binding(root, complete_path),
                original_trigger_id=row['original_trigger_id'])
            guidance = multimode.inspect_modes(root, measured)
            row.update(native_response_identity=identity, proposal_guidance=copy.deepcopy(guidance))
            if guidance['status'] != 'available':
                reason = guidance.get('reason') or '; '.join(guidance.get('reasons', []))
                return row, None, reason or 'The saved native modes lack complete valid numerical guidance; no missing component is treated as physical zero.'
            row.update(native_fit=measured, proposal_mode_count=guidance['mode_count'],
                proposal_scope='Every distinct native cluster has positive numerical proposal mass. Original M1 fit/unknown status is unchanged; this is not a source posterior or a fitted-position claim.')
            return row, measured, None
        representative = retained[0]['representative_initial_mode_index']
        cases = [case for case in native_plan['cases'] if case['initial_mode_index'] == representative]
        if len(cases) != 1:
            return row, None, 'The retained mode has no unique declared native case.'
        measured = dict(complete=_binding(root, complete_path), case_id=cases[0]['case_id'])
        row.update(native_fit=measured, native_response_identity=identity)
        return row, measured, None
    return row, None, 'The M1 result has no available matching sealed native preparation metadata.'


def plan(root, candidate_controller, request):
    """Return manifest/configuration documents only; the controller owns their write."""
    root = Path(root)
    name = request['name']
    W.require(type(name) is str and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name), 'Choose a simple source-study name.')
    ids = request['selected_original_trigger_ids']
    W.require(type(ids) is list and ids and all(type(tid) is int and tid > 0 for tid in ids)
              and len(ids) == len(set(ids)), 'Declare distinct original candidate IDs, including any unknowns to retain.')
    ids = sorted(ids)
    points = copy.deepcopy(request['source_points'])
    W.require(type(points) is list and points and all(type(row['id']) is str and row['id'].strip() for row in points)
              and len({row['id'] for row in points}) == len(points)
              and all(type(row['source_mm']) is list and len(row['source_mm']) == 3
                      and all(type(x) in (int, float) and math.isfinite(x) for x in row['source_mm']) for row in points),
              'Declare distinct source point IDs and finite source coordinates in mm.')
    count, seed, draws, batch = (request[key] for key in ('samples_per_stratum', 'seed_base', 'draws_per_history', 'batch_size'))
    W.require(all(type(value) is int and value > 0 for value in (count, draws, batch))
              and type(seed) is int and 0 <= seed < 2**64, 'Declare positive sample/noise/batch counts and a uint64 seed base.')
    profile, physical, proposal = _physical_profile(root, request['profile_id'])
    energy_steps = request.get('energy_refinement_steps', 12)
    native_steps = request.get('native_refinement_steps', 3)
    W.require(type(energy_steps) is int and energy_steps > 0,
              'Declare a positive energy refinement step count.')
    W.require(type(native_steps) is int and native_steps >= 0,
              'Declare a nonnegative native waveform refinement step count.')
    if 'continuous_proposal_config' in proposal:
        proposal['continuous_proposal_config']['nonlinear_energy'] = dict(max_steps=energy_steps, exact_curvature=True)
    run, report, report_sha = candidate_controller._report(request['candidate_name'], request['report_sha256'])
    bank = next((row for row in candidate_controller._calibrations() if row['id'] == request['calibration_id']), None)
    W.require(bank is not None, 'Choose the explicit center calibration used by the sealed M1 fits.')
    center_sha = candidate_controller._reconstruction_sha(W.safe_path(root, bank['ref']))
    results = {row['original_trigger_id']: row for row in candidate_controller._selected_interactions(report, report_sha, center_sha, ids)}
    report_binding = dict(ref=(run / 'candidate-acquisition.json').relative_to(root).as_posix(), sha256=report_sha)
    archive = dict(ref=(run / 'compton-candidates.sqlite').relative_to(root).as_posix(),
                   sha256=report['artifacts']['compton-candidates.sqlite']['sha256'])
    with closing(sqlite3.connect(W.safe_path(root, archive['ref']).as_uri() + '?mode=ro', uri=True)) as db:
        actual_ids = {row[0] for row in db.execute('SELECT trigger_id FROM triggers')}
    W.require(set(ids) <= actual_ids, 'Select original trigger IDs present in this acquisition.')
    base = OUTPUTS + '/' + name
    manifest = dict(kind='gegi_source_study_v1', title=request.get('title', name),
        acquisition=dict(run_ref=run.relative_to(root).as_posix(), run_name=request['candidate_name'],
                         report=report_binding, candidate_archive=archive, selected_original_trigger_ids=ids),
        source_model=profile['source_model'], source_points=points, candidate_sources=[], stages=[], artifacts=[],
        incident_lines_keV=copy.deepcopy(physical['incident_lines_keV']),
        line_masses=copy.deepcopy(physical['line_masses']),
        line_weight_basis=profile['line_weight_basis'], spatial_scope=profile['spatial_scope'],
        physical_input_profile={key: profile[key] for key in ('ref', 'sha256')},
        calibration=dict(id=bank['id'], ref=bank['ref'], sha256=center_sha),
        preparation=dict(status='metadata_only', samples_per_stratum=count, seed_base=seed,
                         draws_per_history=draws, batch_size=batch, energy_refinement_steps=energy_steps,
                         native_refinement_steps=native_steps,
                         proposal_metric='Single-case proposals retain full-context finite-flight/source-native shapes. Explicit native-mode packets use every saved full9 M1 local metric (the original 34x29 fitting window), without claiming a rebuilt 34x81 shape; the physical target still uses the full observed ADC. Source precision remains unresolved.'),
        candidate_statuses=[], seed_allocation=[])
    documents = []
    strata = len(physical['incident_lines_keV']) * len(physical['branches'])
    histories = strata * count
    W.require(seed + len(ids) * len(points) * (3 * strata + histories) <= 2**64,
              'The declared role and noise seed ranges exceed uint64.')

    def stage(key, kind, output_ref, **fields):
        manifest['stages'].append(dict(key=key, kind=kind, output_ref=output_ref, **fields))

    for tid in ids:
        if tid in results:
            current, measured, reason = _native_case(root, results[tid])
        else:
            current, measured, reason = dict(original_trigger_id=tid, fit_status='unknown_no_matching_sealed_fit'), None, 'No completed M1 fit matches this acquisition, archive and explicit center calibration.'
        current['source_study_status'] = 'prepared' if measured else 'unsupported'
        if reason:
            current['unsupported_reason'] = reason
        manifest['candidate_statuses'].append(current)
        for source_index, point in enumerate(points):
            guided_seeds = list(range(seed, seed + strata))
            kn_seeds = list(range(seed + strata, seed + 2 * strata))
            energy_seeds = list(range(seed + 2 * strata, seed + 3 * strata))
            noise_base = seed + 3 * strata
            allocation = dict(original_trigger_id=tid, source_id=point['id'], guided_seeds=guided_seeds,
                kn_seeds=kn_seeds, kn_energy_seeds=energy_seeds,
                future_noise=dict(seed_base=noise_base, seed_count=histories, draws_per_history=draws))
            manifest['seed_allocation'].append(allocation)
            seed += 3 * strata + histories
            pair = base + f'/candidate-{tid}/source-{source_index}'
            key = f'candidate-{tid}-source-{source_index}'
            case = dict(original_trigger_id=tid, source_id=point['id'], source_mm=point['source_mm'],
                        status='prepared' if measured else 'unsupported')
            manifest['candidate_sources'].append(case)
            if measured is None:
                case['unsupported_reason'] = reason
                stage(key + '-unsupported', 'unsupported', pair + '/unsupported.json',
                      status='unsupported', unsupported_reason=reason, original_trigger_id=tid, source_id=point['id'])
                continue
            multimode = measured.get('kind') == MULTIMODE_FIT_KIND
            if multimode:
                case.update(proposal_kind=MULTIMODE_PROPOSAL_KIND,
                    proposal_mode_masses=MULTIMODE_MASSES,
                    proposal_scope='One total N for this original event/line/branch; all distinct native clusters enter the joint continuous/conditional-atom proposal. M1 status and physical/native unknowns are retained.')
            experiments = {}
            for lane, seeds in (('guided', guided_seeds), ('kn', kn_seeds)):
                experiment = dict(kind=EXPERIMENT_KIND, **copy.deepcopy(physical), original_trigger_id=tid,
                    source_model=profile['source_model'],
                    measured_fit=copy.deepcopy(measured), source_mm=copy.deepcopy(point['source_mm']),
                    source_choice='Explicit user-declared source point; no truth or saved source selection.',
                    samples_per_stratum=count, seeds=seeds,
                    physical_input_profile=copy.deepcopy(manifest['physical_input_profile']),
                    scope='Declared single-photon conditional ADC target. All line/branch draws, both orders, zeros and unknowns retain their original denominators. Source accuracy and uncertainty remain unresolved.')
                experiment['proposal'] = (copy.deepcopy(proposal) if lane == 'guided' else
                    dict(kind='gegi_kn_box_history_proposal_v1', component_counts=[count], energy_seeds=energy_seeds))
                if lane == 'guided':
                    if multimode:
                        experiment['proposal'].update(kind=MULTIMODE_PROPOSAL_KIND, mode_masses=MULTIMODE_MASSES)
                    else:
                        experiment['proposal']['numerical_shape_request'] = dict(
                            kind='finite_flight_full_context_saved_nodes_v1', archive=copy.deepcopy(archive),
                            output_ref=base + f'/candidate-{tid}/proposal-shape.json')
                        if 'continuous_proposal_config' in proposal:
                            experiment['source_native_refinement'] = dict(max_steps=native_steps)
                            experiment['proposal']['source_native_shapes_request'] = dict(
                                output_ref=pair + '/source-native/shapes.json')
                if lane == 'kn':
                    experiment['future_selection'] = dict(draws_per_history=draws, noise_seed_base=noise_base, batch_size=batch)
                ref = pair + '/' + lane + '-experiment.json'
                documents.append(dict(ref=ref, document=experiment))
                experiments[lane] = dict(ref=ref, sha256=sha256(W.encoded(experiment)).hexdigest())
            guided, kn = pair + '/guided', pair + '/kn'
            guided_full, kn_full, selection = pair + '/guided-full', pair + '/kn-full', pair + '/selection'
            case.update(guided_prefix_ref=guided, kn_prefix_ref=kn, numerator_ref=guided_full, selection_ref=selection,
                        diagnostic_ref=pair + '/diagnostic.json')
            inputs = dict(acquisition=report_binding, candidate_archive=archive,
                          physical_input_profile=manifest['physical_input_profile'], sealed_m1=results[tid])
            if 'continuous_proposal_config' in proposal and not multimode:
                native_prefix = pair + '/source-native'
                stage(key + '-source-native-prepare', 'source_native_prepare', native_prefix + '/plan.json',
                      experiment_ref=experiments['guided']['ref'], archive_ref=archive['ref'], inputs=inputs)
                stage(key + '-source-native-fit', 'source_native_fit', native_prefix + '/RUN_COMPLETE.json', inputs=inputs)
                stage(key + '-source-native-shapes', 'source_native_shapes', native_prefix + '/shapes.json',
                      plan_ref=native_prefix + '/plan.json', result_ref=native_prefix + '/RUN_COMPLETE.json', inputs=inputs)
            for lane, prefix, full in (('guided', guided, guided_full), ('kn', kn, kn_full)):
                fields = dict(proposal=lane, experiment_ref=experiments[lane]['ref'],
                              inputs=dict(inputs, experiment=experiments[lane]))
                if lane == 'kn':
                    fields['reference_prefix_ref'] = guided
                stage(key + '-' + lane + '-prepare', 'latent_prepare', prefix + '/plan.json', **fields)
                stage(key + '-' + lane + '-native', 'native', prefix + '/native-complete.json', inputs=inputs)
                stage(key + '-' + lane + '-full', 'full_prepare', full + '/prepared.json',
                      prefix_ref=prefix, archive_ref=archive['ref'], original_trigger_id=tid, inputs=inputs)
                stage(key + '-' + lane + '-numerator', 'numerator', full + '/score.json', inputs=inputs)
            stage(key + '-selection', 'selection', selection + '/selection-mass.json', full_output_ref=kn_full,
                  archive_ref=archive['ref'], draws_per_history=draws, noise_seed_base=noise_base, batch_size=batch, inputs=inputs)
            stage(key + '-normalization', 'normalization', pair + '/diagnostic.json',
                  numerator_refs=[guided_full], selection_refs=[selection], inputs=inputs)
    comparison_cases=[{key:copy.deepcopy(row[key]) for key in
        ('original_trigger_id','source_id','status','diagnostic_ref','unsupported_reason') if key in row}
        for row in manifest['candidate_sources']]
    comparison_fields=dict(candidate_sources=comparison_cases,
        inputs=dict(acquisition=report_binding,candidate_archive=archive,physical_input_profile=manifest['physical_input_profile']))
    if all(row['status']=='unsupported' for row in comparison_cases):
        comparison_fields.update(status='unsupported',unsupported_reason='No selected original candidate has a supported diagnostic source model.')
    stage('source-comparison','comparison',base + '/comparison.json',**comparison_fields)
    return dict(manifest_ref=base + '/study.json', manifest=manifest, documents=documents)
