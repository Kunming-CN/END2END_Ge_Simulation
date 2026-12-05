"""Compose bound exact-line inputs for independent photons at one common point.

Every requested line needs an explicit positive *photon* weight. Activities,
decay branching yields, cascade correlations and different source positions are
not inferred. Original energy groups/atom IDs, sample denominators and producer
records are copied, never pooled, interpolated across energies or resampled.

API: assemble(root, {'cs': profile_binding, 'co': profile_binding},
              [{'profile_id': 'cs', 'incident_keV': 661.657, 'photon_weight': 1.},
               {'profile_id': 'co', 'incident_keV': 1173.228, 'photon_weight': 1.},
               {'profile_id': 'co', 'incident_keV': 1332.492, 'photon_weight': 1.}],
              '.local/gegi-source-model-inputs/declared-photon-mixture')
These example equal photon weights are not derived from isotope activities.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path

PROFILE_KIND = 'gegi_source_model_input_profile_v1'
KERNEL_KIND = 'gegi_exact_line_photon_mixture_kernel_v1'
SOURCE_MODEL = 'mixed_single_photon'
MIXED_LINES_KEV = [661.657, 1173.228, 1332.492]
WEIGHT_MEASURE = 'explicit_relative_emitted_photon_line_weights'
SPATIAL_SCOPE = 'one_common_source_position_per_hypothesis'
UNSUPPORTED = ['decay_cascades', 'inter_photon_correlations', 'waveform_overlap',
               'background', 'different_isotope_source_positions', 'passive_scattered_incident_photons']


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                       allow_nan=False) + '\n').encode('utf-8')


def _path(root, ref):
    path = Path(ref)
    path = (path if path.is_absolute() else root / path).resolve()
    _need(path.is_relative_to(root), 'Keep photon-mixture files inside this project.')
    return path


def _binding(root, path, body=None):
    return {'ref': path.relative_to(root).as_posix(),
            'sha256': sha256(path.read_bytes() if body is None else body).hexdigest()}


def _read(root, binding, seen):
    _need(isinstance(binding, dict) and set(binding) == {'ref', 'sha256'}, 'Bind each original input by exact ref and sha256.')
    path = _path(root, binding['ref'])
    body = path.read_bytes()
    _need(_binding(root, path, body) == binding, 'A declared photon input changed: ' + binding['ref'])
    seen[binding['ref']] = deepcopy(binding)
    return body


def _data_release(profile, kernel):
    release = kernel.get('native_data_release')
    if release is not None:
        _need(release.get('name') and release.get('version'), 'Keep the native electromagnetic data release identity.')
        return {key: release[key] for key in ('name', 'version')}
    exact = profile.get('provenance', {}).get('existing_exact_cs', {})
    version = exact.get('native_data_version')
    _need(version is not None and exact.get('kernel_sha256') and exact.get('capture_sha256'),
          'This kernel lacks a bound native data release; provide its existing provenance, not an assumed version.')
    return {'name': 'G4EMLOW', 'version': version}


def _profiles(root, bindings, seen):
    _need(isinstance(bindings, dict) and bindings and all(type(key) is str and key for key in bindings),
          'Declare named existing physical-input profiles.')
    result = {}
    for key, bound in bindings.items():
        profile = json.loads(_read(root, bound, seen))
        _need(profile.get('kind') == PROFILE_KIND, 'Use existing single-photon physical-input profiles.')
        physical = profile['physical_model']
        kernel_binding = physical['physical_inputs']['kernel']
        kernel = json.loads(_read(root, kernel_binding, seen))
        _need(physical['branches'] == ['absorption', 'escape'] and
              kernel['incident_energies_keV'] == [row['incident_keV'] for row in kernel['incident_groups']] and
              len(set(kernel['incident_energies_keV'])) == len(kernel['incident_energies_keV']),
              'Retain original exact energy groups and the complete single-photon branches.')
        result[key] = {'profile': profile, 'profile_binding': bound, 'kernel': kernel,
                       'kernel_binding': kernel_binding, 'native_data_release': _data_release(profile, kernel)}
    first = next(iter(result.values()))
    for item in result.values():
        _need(item['kernel']['native_metadata'] == first['kernel']['native_metadata'] and
              item['native_data_release'] == first['native_data_release'] and
              item['kernel']['cosine_bin_centers'] == first['kernel']['cosine_bin_centers'] and
              item['kernel']['cosine_bin_edges'] == first['kernel']['cosine_bin_edges'],
              'Do not combine incompatible native physics/material/data identities or angular grids.')
    # Even an unselected overlapping energy must not silently pick another empirical roster.
    groups = {}
    for item in result.values():
        for group in item['kernel']['incident_groups']:
            energy = group['incident_keV']
            body = _encoded(group)
            _need(energy not in groups or groups[energy] == body,
                  'Conflicting original empirical groups at exact energy ' + str(energy) + ' keV.')
            groups[energy] = body
    return result


def compose_kernel(root, profile_bindings, line_weights):
    """Return one directly usable conditional kernel; no physics is evaluated."""
    root = Path(root).resolve()
    seen = {}
    profiles = _profiles(root, profile_bindings, seen)
    _need(isinstance(line_weights, list) and line_weights, 'Declare each exact line and its positive photon weight.')
    energies, groups, provenance, weights = [], [], [], []
    for row in line_weights:
        _need(isinstance(row, dict) and set(row) == {'profile_id', 'incident_keV', 'photon_weight'},
              'Each line requires profile_id, exact incident_keV and photon_weight; activities are not photon weights.')
        key, energy, weight = (row[name] for name in ('profile_id', 'incident_keV', 'photon_weight'))
        _need(key in profiles and type(energy) in (int, float) and math.isfinite(energy) and energy > 0 and
              type(weight) in (int, float) and math.isfinite(weight) and weight > 0,
              'Use a bound profile, an exact positive line energy and an explicit positive emitted-photon weight.')
        item = profiles[key]
        kernel = item['kernel']
        _need(energy in item['profile']['physical_model']['incident_lines_keV'] and energy in kernel['incident_energies_keV'],
              'Requested exact line is not declared by this profile: ' + str(energy) + ' keV. 661.657 and 662 are distinct.')
        _need(energy not in energies, 'Declare one explicit weight for each exact line; duplicate energies are ambiguous.')
        index = kernel['incident_energies_keV'].index(energy)
        group = deepcopy(kernel['incident_groups'][index])
        energies.append(energy); groups.append(group); weights.append(weight)
        provenance.append({'incident_keV': energy, 'profile_id': key,
            'source_profile': deepcopy(item['profile_binding']), 'source_kernel': deepcopy(item['kernel_binding']),
            'source_group_index': index, 'source_group_sha256': sha256(_encoded(group)).hexdigest(),
            'source_model_label': item['profile']['source_model'],
            'native_data_release': deepcopy(item['native_data_release'])})
    total = math.fsum(weights)
    _need(math.isfinite(total) and total > 0., 'The explicitly declared photon weights need a finite positive total.')
    masses = [weight / total for weight in weights]
    first = next(iter(profiles.values()))
    absent = set()
    headers = {}
    for key, item in profiles.items():
        kernel = item['kernel']
        absent.update(kernel.get('explicit_unrepresented_incident_energies_keV', []))
        absent.update(kernel['incident_energies_keV'])
        headers[key] = {name: deepcopy(value) for name, value in kernel.items() if name != 'incident_groups'}
    absent.difference_update(energies)
    document = {'kind': KERNEL_KIND, 'incident_energies_keV': energies, 'incident_groups': groups,
        'cosine_bin_centers': deepcopy(first['kernel']['cosine_bin_centers']),
        'cosine_bin_edges': deepcopy(first['kernel']['cosine_bin_edges']),
        'native_metadata': deepcopy(first['kernel']['native_metadata']),
        'native_data_release': deepcopy(first['native_data_release']),
        'explicit_unrepresented_incident_energies_keV': sorted(absent),
        'line_provenance': provenance, 'original_kernel_headers': headers,
        'line_weights': deepcopy(line_weights), 'weight_measure': WEIGHT_MEASURE,
        'declared_total_photon_weight': total, 'line_masses': masses,
        'spatial_scope': SPATIAL_SCOPE, 'unsupported': UNSUPPORTED,
        'input_bindings': list(seen.values()),
        'producer_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'kernel': 'Exact incident-energy selection with unchanged per-line empirical angular/residual atoms. No interpolation across incident energies, pooling of sample indices or replacement of exact lines. Original sample counts/seeds/producer records remain in original_kernel_headers, addressed by line_provenance.source_group_index.',
        'scope': 'Independent single photons from one common source point per hypothesis. Explicit photon line weights divided by their declared total; no isotope-activity or decay-yield conversion. Cascades, overlap, background and separate isotope source positions remain unsupported.'}
    return document


def _coefficient_identity(recipe):
    basis = deepcopy(recipe['base_rate_basis'])
    basis.pop('trial_plan_sha256', None)  # Portable grid rebinding changes only this reference.
    return {'base_rate_basis': basis, 'rate_extensions': recipe['rate_extensions'],
        'coefficient_support_keV': recipe['coefficient_support_keV'],
        'native_first_scatter_electron_rest_keV': recipe['native_first_scatter_electron_rest_keV'],
        'canonical_second_scatter_electron_rest_keV': recipe['canonical_second_scatter_electron_rest_keV'],
        'measure': recipe['measure']}


def validate_profile(root, profile):
    """Admit local or portable mixed inputs without opening historical sources.

    Historical provenance can retain a local ref or only its source sha256.
    Runtime dependencies are solely this profile's own physical bindings; the
    embedded original headers/group digests carry per-line source identities.
    """
    root = Path(root).resolve()
    _need(profile.get('kind') == PROFILE_KIND and profile.get('source_model') == SOURCE_MODEL and
          profile.get('weight_measure') == WEIGHT_MEASURE and profile.get('spatial_scope') == SPATIAL_SCOPE,
          'Use the explicitly declared independent-photon mixed profile at one common source point.')
    physical = profile['physical_model']
    inputs = physical['physical_inputs']
    _need(physical['incident_lines_keV'] == MIXED_LINES_KEV and physical['branches'] == ['absorption', 'escape'],
          'The mixed profile requires exact 661.657/1173.228/1332.492-keV single-photon lines.')
    seen = {}
    for role in ('geometry', 'grid', 'kernel', 'normalization', 'passive_rates'):
        _read(root, inputs[role], seen)
    for table in inputs['rate_tables']:
        _read(root, table, seen)
    kernel = json.loads(_read(root, inputs['kernel'], seen))
    _need(kernel.get('kind') == KERNEL_KIND and kernel['incident_energies_keV'] == MIXED_LINES_KEV and
          kernel['incident_energies_keV'] == [group['incident_keV'] for group in kernel['incident_groups']] and
          kernel.get('weight_measure') == WEIGHT_MEASURE and kernel.get('spatial_scope') == SPATIAL_SCOPE,
          'The bound common kernel must retain every exact declared line and the independent-photon measure.')
    lines = profile['line_weights']
    _need(lines == kernel['line_weights'] and [row['incident_keV'] for row in lines] == MIXED_LINES_KEV and
          all(type(row['photon_weight']) in (int, float) and math.isfinite(row['photon_weight']) and row['photon_weight'] > 0.
              for row in lines), 'Retain the explicitly declared positive per-line emitted-photon weights.')
    total = math.fsum(row['photon_weight'] for row in lines)
    masses = [row['photon_weight'] / total for row in lines]
    _need(math.isfinite(total) and total == kernel['declared_total_photon_weight'] and
          masses == physical['line_masses'] == kernel['line_masses'],
          'Line masses must be the declared photon weights divided by their explicit total.')
    _need(len(kernel['line_provenance']) == len(MIXED_LINES_KEV), 'Keep one original provenance record for every exact line.')
    for line, group, provenance in zip(lines, kernel['incident_groups'], kernel['line_provenance'], strict=True):
        source = kernel['original_kernel_headers'][line['profile_id']]
        index = provenance['source_group_index']
        _need(provenance['incident_keV'] == line['incident_keV'] and provenance['profile_id'] == line['profile_id'] and
              type(index) is int and 0 <= index < len(source['incident_energies_keV']) and
              source['incident_energies_keV'][index] == line['incident_keV'] and
              provenance['source_group_sha256'] == sha256(_encoded(group)).hexdigest(),
              'Original exact energy, group index, empirical atoms or sample records changed.')
        _need(source['native_metadata'] == kernel['native_metadata'] and
              provenance['native_data_release'] == kernel['native_data_release'],
              'An embedded source has incompatible native material/model/data identity.')
        _need('native_seed_by_model_and_energy' in source and 'split' in source and
              ('native_expected_samples_per_energy' in source or 'sample_counts' in source),
              'Retain each original kernel\'s seeds, development/heldout split and sampling denominators.')
        for key in ('source_profile', 'source_kernel'):
            digest = provenance[key]['sha256']
            _need(type(digest) is str and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest),
                  'Retain the exact original source hash; historical refs are optional provenance only.')
    normal = json.loads(_read(root, inputs['normalization'], seen))
    recipe = normal['recipe']
    _need(recipe['inputs_sha256']['kernel'] == inputs['kernel']['sha256'] and recipe['line_energies_keV'] == MIXED_LINES_KEV,
          'Bind the coefficient context to this common kernel and all three exact lines.')
    passive = json.loads(_read(root, inputs['passive_rates'], seen))
    passive_table = _path(root, inputs['passive_rates']['ref']).parent / passive['table']['name']
    _need(sha256(passive_table.read_bytes()).hexdigest() == passive['table']['sha256'], 'The bound passive table changed.')
    return kernel


def assemble(root, profile_bindings, line_weights, output):
    """Write a new pure-input profile/kernel/context using compatible saved tables."""
    root = Path(root).resolve()
    output = _path(root, output)
    _need(output.is_relative_to(root / '.local') and output != root / '.local', 'Save new mixture inputs under .local.')
    seen = {}
    profiles = _profiles(root, profile_bindings, seen)
    kernel = compose_kernel(root, profile_bindings, line_weights)
    _need(kernel['incident_energies_keV'] == MIXED_LINES_KEV,
          'The registered mixed profile requires explicit 661.657/1173.228/1332.492-keV lines in that order; use compose_kernel for other exact-line inputs.')
    first = next(iter(profiles.values()))
    template = first['profile']
    physical = deepcopy(template['physical_model'])
    reference_inputs = physical['physical_inputs']
    reference_recipe = None
    reference_passive = None
    for item in profiles.values():
        model = item['profile']['physical_model']
        inputs = model['physical_inputs']
        _need(all(model[key] == physical[key] for key in ('azimuth_samples', 'branches', 'first_interaction_onset_prior')),
              'Combined profiles need the same single-photon branch, onset and azimuth conventions.')
        for role in ('geometry', 'grid', 'normalization', 'passive_rates'):
            _read(root, inputs[role], seen)
        _need(inputs['geometry']['sha256'] == reference_inputs['geometry']['sha256'] and
              {row['sha256'] for row in inputs['rate_tables']} == {row['sha256'] for row in reference_inputs['rate_tables']},
              'Combined profiles need the identical existing geometry and initialized coefficient tables.')
        for table in inputs['rate_tables']:
            _read(root, table, seen)
        recipe = json.loads(_read(root, inputs['normalization'], seen))['recipe']
        grid_hash = recipe.get('trial_grid_sha256', recipe['base_rate_basis']['trial_plan_sha256'])
        _need(recipe['inputs_sha256']['kernel'] == inputs['kernel']['sha256'] and grid_hash == inputs['grid']['sha256'],
              'An original coefficient context must bind its actual original kernel and grid.')
        identity = _coefficient_identity(recipe)
        _need(reference_recipe is None or identity == _coefficient_identity(reference_recipe),
              'Coefficient recipes have incompatible physical measures, rates or electron-mass conventions.')
        if reference_recipe is None:
            reference_recipe = deepcopy(recipe)
        passive = json.loads(_read(root, inputs['passive_rates'], seen))
        passive_identity = {key: passive[key] for key in ('kind', 'asset_sha256', 'geometry_sha256', 'geant4_version', 'physics', 'units', 'table')}
        _need(reference_passive is None or passive_identity == reference_passive,
              'Combined profiles need identical passive material/physics tables.')
        reference_passive = passive_identity
        passive_table = _path(root, inputs['passive_rates']['ref']).parent / passive['table']['name']
        _read(root, _binding(root, passive_table), seen)
        _need(sha256(passive_table.read_bytes()).hexdigest() == passive['table']['sha256'], 'The original passive table changed.')
    # Exact incident anchors must already exist; composition never queries new rates.
    rate_energies = set()
    for table in reference_inputs['rate_tables']:
        for row in csv.DictReader(io.StringIO(_read(root, table, seen).decode())):
            energy = float(row['energy_keV'])
            _need(energy not in rate_energies, 'Initialized coefficient anchor energies overlap.')
            rate_energies.add(energy)
    _need(all(energy in rate_energies for energy in kernel['incident_energies_keV']),
          'An exact requested incident-energy coefficient anchor is missing; do not substitute a neighboring energy.')
    passive_rows = list(csv.DictReader(io.StringIO(passive_table.read_text(encoding='utf-8'))))
    _need(all(any(row['material'] == material and float(row['energy_keV']) == energy for row in passive_rows)
              for energy in kernel['incident_energies_keV'] for material in ('G4_Al', 'G4_AIR')),
          'The existing passive tables need every exact requested incident line.')
    payload = {'kernel.json': _encoded(kernel)}
    kernel_binding = _binding(root, output / 'kernel.json', payload['kernel.json'])
    # This is a coefficient loader recipe, not reused or newly computed normalization cases.
    recipe = deepcopy(reference_recipe)
    recipe['inputs_sha256'] = {'kernel': kernel_binding['sha256']}
    recipe['line_energies_keV'] = kernel['incident_energies_keV']
    recipe.pop('reference_only_energy_keV', None)
    recipe['unsupported'] = deepcopy(UNSUPPORTED)
    payload['coefficient-context.json'] = _encoded({'kind': 'gegi_coefficient_input_context_v1', 'recipe': recipe,
        'original_contexts': [item['profile']['physical_model']['physical_inputs']['normalization'] for item in profiles.values()],
        'scope': 'Existing initialized coefficient recipe rebound to the exact-line common kernel. No cached normalization cases or new normalization computation are supplied.'})
    physical.update(incident_lines_keV=kernel['incident_energies_keV'], line_masses=kernel['line_masses'])
    physical['physical_inputs']['kernel'] = kernel_binding
    physical['physical_inputs']['normalization'] = _binding(root, output / 'coefficient-context.json', payload['coefficient-context.json'])
    profile = {'kind': PROFILE_KIND, 'source_model': SOURCE_MODEL,
        'title': 'Declared independent-photon exact-line mixture', 'physical_model': physical,
        'proposal': deepcopy(template['proposal']), 'line_weights': deepcopy(line_weights),
        'weight_measure': WEIGHT_MEASURE, 'spatial_scope': SPATIAL_SCOPE, 'unsupported': UNSUPPORTED,
        'provenance': {'kind': 'gegi_exact_line_photon_input_composition_v1', 'profiles': deepcopy(profile_bindings),
            'original_photon_weight_total': kernel['declared_total_photon_weight'], 'new_native_samples': 0, 'new_coefficient_queries': 0},
        'scope': kernel['scope']}
    payload['profile.json'] = _encoded(profile)
    receipt = {'kind': 'gegi_exact_line_photon_input_assembly_v1', 'status': 'assembled_existing_single_photon_inputs',
        'profile': _binding(root, output / 'profile.json', payload['profile.json']),
        'kernel': kernel_binding, 'incident_lines_keV': kernel['incident_energies_keV'], 'line_masses': kernel['line_masses'],
        'input_bindings': list(seen.values()), 'new_native_samples': 0, 'new_coefficient_queries': 0,
        'new_physical_histories': 0, 'new_normalization_cases': 0,
        'producer': _binding(root, Path(__file__).resolve())}
    payload['COMPLETE.json'] = _encoded(receipt)
    for name, body in payload.items():
        path = output / name
        _need(not path.exists() or path.read_bytes() == body, 'Preserve a different existing photon-mixture output: ' + name)
    output.mkdir(parents=True, exist_ok=True)
    for name, body in payload.items():
        path = output / name
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(body)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True,
                        help='JSON with profiles:{name:{ref,sha256}}, lines:[{profile_id,incident_keV,photon_weight}].')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    declaration = json.loads(args.declaration.read_text(encoding='utf-8'))
    _need(set(declaration) == {'profiles', 'lines', 'weight_measure', 'spatial_scope'} and
          declaration['weight_measure'] == WEIGHT_MEASURE and declaration['spatial_scope'] == SPATIAL_SCOPE,
          'Explicitly declare relative emitted-photon weights and one common source position per hypothesis.')
    result = assemble(args.root, declaration['profiles'], declaration['lines'], args.output)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
