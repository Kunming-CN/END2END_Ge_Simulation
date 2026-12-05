"""Build/install the explicit portable physical-input bank; standard library only."""
from __future__ import annotations

import argparse
import copy
import hashlib
import io
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile

KIND = 'gegi_source_model_bundle_v1'
PROFILE_KIND = 'gegi_source_model_input_profile_v1'
MANIFEST = 'BUNDLE.json'
STAMP = (1980, 1, 1, 0, 0, 0)
INPUT_ROOT = '.local/gegi-source-model-inputs'
PROFILE_ROOT = '.local/gegi-saved-inputs/source-models'
MODELS = {
    'co60_single_photon': dict(prefix='co60', title='Corrected GeGI Co-60 model inputs',
        description_title='Corrected GeGI Co-60 physical model inputs', lines='1173.228/1332.492',
        unsupported='Co-60 cascade/overlap inference and passive-scattered incident photons are unsupported.'),
    'cs137_single_photon': dict(prefix='cs137', title='GeGI Cs-137 661.657-keV model inputs',
        description_title='GeGI Cs-137 661.657-keV physical model inputs', lines='661.657',
        unsupported='Cs-137 full-decay/cascade/overlap source inference and passive-scattered incident photons are unsupported.'),
    'mixed_single_photon': dict(prefix='photon-mixture', title='GeGI exact-line single-photon mixture inputs',
        description_title='GeGI exact-line single-photon mixture inputs', lines='661.657/1173.228/1332.492',
        unsupported='Photon weights are explicitly declared, not inferred from activities. Different isotope positions, decay cascades, overlap, background and passive-scattered incident photons are unsupported.'),
}
PHYSICAL_FIELDS = ('azimuth_samples', 'branches', 'first_interaction_onset_prior',
                   'incident_lines_keV', 'line_masses')
KERNEL_FIELDS = ('kind', 'scope', 'cosine_bin_centers', 'cosine_bin_edges',
    'explicit_unrepresented_incident_energies_keV', 'incident_energies_keV', 'incident_groups',
    'kernel', 'native_data_release', 'native_expected_samples_per_energy',
    'native_seed_by_model_and_energy', 'input_sha256', 'producer_sha256', 'sampler_source_sha256',
    'split', 'initialized_build_sha256', 'max_abs_energy_closure_keV')
CS_KERNEL_FIELDS = ('capture_sha256', 'parent_archive_sha256', 'source_sha256',
    'sample_counts', 'development_counts', 'heldout_counts', 'global_support',
    'historical_662_keV', 'invalid_source_rows', 'missing_source_rows', 'max_free_control_cosine_error')
MIXTURE_FIELDS = ('line_weights', 'line_masses', 'declared_total_photon_weight', 'weight_measure',
                  'spatial_scope', 'unsupported', 'line_provenance')
NATIVE_FIELDS = ('kind', 'LivermoreDataDir', 'SampleSecondaries_tmin_keV', 'Z', 'atomic_deexcitation',
    'binding_energy_policy', 'couple_index', 'density_g_cm3', 'geant4_version',
    'geant4_version_number', 'material', 'model_names', 'native_electron_rest_keV',
    'production_range_cut_mm', 'project_electron_rest_keV', 'random_engine',
    'registered_geometry_or_transport', 'threads')
PASSIVE_FIELDS = ('kind', 'asset_sha256', 'geometry_sha256', 'geant4_version', 'physics',
    'primaries', 'returncode', 'table', 'units', 'source_sha256', 'sources', 'binary_sha256',
    'initialized_macro_sha256', 'original_macro_sha256')


def _need(condition, message):
    if not condition:
        raise ValueError(message)


def _encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def _sha(body):
    return hashlib.sha256(body).hexdigest()


def _relative(value):
    _need(type(value) is str and value and '\\' not in value and ':' not in value,
          'Use a relative package path.')
    path = PurePosixPath(value)
    _need(not path.is_absolute() and all(part not in ('', '.', '..') for part in value.split('/')),
          'Unsafe package path: ' + value)
    return value


def _local(root, ref):
    root = Path(root).resolve()
    candidate = Path(ref)
    if candidate.is_absolute():
        _need(candidate.is_relative_to(root), 'Keep source-model files inside the project.')
        ref = candidate.relative_to(root).as_posix()
    ref = _relative(str(ref))
    path = root
    for part in PurePosixPath(ref).parts:
        path = path / part
        if path.exists() or path.is_symlink():
            info = path.lstat()
            _need(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0)
                  & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400), 'Linked source-model path refused.')
    return path


def _pick(value, keys):
    return {key: copy.deepcopy(value[key]) for key in keys if key in value}


def _read_source(root, binding):
    path = _local(root, binding['ref'])
    body = path.read_bytes()
    _need(_sha(body) == binding['sha256'], 'A declared physical input changed: ' + path.name)
    return path, body


def _rebind(value, hashes):
    if isinstance(value, dict):
        return {key: _rebind(child, hashes) for key, child in value.items()}
    if isinstance(value, list):
        return [_rebind(child, hashes) for child in value]
    return hashes.get(value, value) if isinstance(value, str) else value


def _profile_model(profile):
    _need(profile.get('kind') == PROFILE_KIND and profile.get('source_model') in MODELS,
          'Choose a supported exact-line single-photon physical-input profile.')
    if profile['source_model'] == 'cs137_single_photon':
        physical = profile['physical_model']
        _need(physical['incident_lines_keV'] == [661.657] and physical['line_masses'] == [1],
              'The Cs-137 single-photon profile requires exactly 661.657 keV with line mass 1.')
    if profile['source_model'] == 'mixed_single_photon':
        physical = profile['physical_model']
        _need(physical['incident_lines_keV'] == [661.657, 1173.228, 1332.492] and
              len(physical['line_masses']) == 3 and all(type(x) in (int, float) and math.isfinite(x) and x > 0.
              for x in physical['line_masses']) and math.isclose(math.fsum(physical['line_masses']), 1., abs_tol=1e-14),
              'The mixed model requires three exact lines and positive normalized emitted-photon masses.')
    return MODELS[profile['source_model']]


def _identifier(manifest):
    _need(manifest.get('source_model') in MODELS, 'Unsupported physical source model.')
    identity = {key: value for key, value in manifest.items() if key != 'bundle_id'}
    return MODELS[manifest['source_model']]['prefix'] + '-' + _sha(_encoded(identity))[:20]


def _write_identical(path, body):
    if path.exists():
        _need(path.is_file() and path.read_bytes() == body, 'Preserve the different existing file: ' + path.name)
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as stream:
        stream.write(body)
    return True


def build(root, profile_ref, archive):
    """Export only the physical loader's explicit inputs and passive CSV attachment."""
    root = Path(root).resolve()
    profile_path = _local(root, profile_ref)
    original_profile = profile_path.read_bytes()
    profile = json.loads(original_profile)
    model = _profile_model(profile)
    physical = profile['physical_model']
    inputs = physical['physical_inputs']
    _need(set(inputs) == {'geometry', 'grid', 'kernel', 'normalization', 'passive_rates', 'rate_tables'}
          and len(inputs['rate_tables']) == 6, 'Use the explicit five physical roles and six rate tables.')
    payload, members = {}, []

    def add(role, member, body, source=None, derivation='original_bytes', source_kind=None):
        _relative(member)
        _need(member not in payload, 'Repeated physical bundle member.')
        payload[member] = body
        record = dict(role=role, member=member, sha256=_sha(body), bytes=len(body), derivation=derivation)
        if source is not None:
            record['source'] = dict(sha256=_sha(source), bytes=len(source))
            if source_kind:
                record['source']['kind'] = source_kind
        members.append(record)
        return dict(ref=member, sha256=record['sha256'])

    original = {}
    for role in ('geometry', 'grid', 'kernel', 'normalization', 'passive_rates'):
        original[role] = _read_source(root, inputs[role])
    bindings = {}
    bindings['geometry'] = add('geometry', 'inputs/geometry.gdml', original['geometry'][1], original['geometry'][1])
    kernel = json.loads(original['kernel'][1])
    if profile['source_model'] == 'cs137_single_photon':
        _need(kernel['incident_energies_keV'] == [661.657],
              'Package the exact 661.657-keV native kernel; a 662-keV kernel is a different input.')
    kernel_fields = KERNEL_FIELDS + CS_KERNEL_FIELDS if profile['source_model'] == 'cs137_single_photon' else KERNEL_FIELDS
    portable_kernel = _pick(kernel, kernel_fields)
    if profile['source_model'] == 'mixed_single_photon':
        from gegi_photon_input_mixture import validate_profile
        validate_profile(root, profile)
        portable_kernel.update(_pick(kernel, MIXTURE_FIELDS))
        for line in portable_kernel['line_provenance']:
            for role in ('source_profile', 'source_kernel'):
                line[role] = _pick(line[role], ('sha256',))
        portable_kernel['source_input_sha256'] = [row['sha256'] for row in kernel['input_bindings']]
        portable_kernel['original_kernel_headers'] = {}
        for key, original_header in kernel['original_kernel_headers'].items():
            header = _pick(original_header, KERNEL_FIELDS + CS_KERNEL_FIELDS)
            header['native_metadata'] = _pick(original_header['native_metadata'], NATIVE_FIELDS)
            portable_kernel['original_kernel_headers'][key] = header
    portable_kernel['native_metadata'] = _pick(kernel['native_metadata'], NATIVE_FIELDS)
    bindings['kernel'] = add('kernel', 'inputs/kernel.json', _encoded(portable_kernel), original['kernel'][1],
        'Physical kernel tables, semantics and native seed/model provenance; diagnostic residual reports omitted.', kernel['kind'])
    grid = json.loads(original['grid'][1])
    portable_grid = dict(kind='gegi_coefficient_grid_context_v1', **_pick(grid, ('rate_basis', 'rate_request', 'software', 'source_sha256')),
        scope='Initialized coefficient-grid provenance only. No observed candidate, measurement errors, source trial points or source selection.')
    bindings['grid'] = add('grid', 'inputs/grid.json', _encoded(portable_grid), original['grid'][1],
        'Coefficient context without old observations or source-search grid.', grid['kind'])
    normal = json.loads(original['normalization'][1])
    replacements = {inputs['kernel']['sha256']: bindings['kernel']['sha256'],
                    inputs['grid']['sha256']: bindings['grid']['sha256']}
    compact = dict(kind='gegi_coefficient_input_context_v1', recipe=_rebind(normal['recipe'], replacements),
        scope='Complete original coefficient recipe with packaged kernel/grid hashes. This is coefficient input context, not cached topology normalization, observed-code likelihood or source inference. No normalization_cases are included.')
    bindings['normalization'] = add('normalization', 'inputs/coefficient-context.json', _encoded(compact),
        original['normalization'][1], 'Complete recipe only; kernel/grid references rebound to packaged bytes.', normal['kind'])
    for index, binding in enumerate(inputs['rate_tables']):
        _, body = _read_source(root, binding)
        bindings.setdefault('rate_tables', []).append(add('rate_table_' + str(index), f'inputs/rates-{index}.csv', body, body))
    passive_path, passive_body = original['passive_rates']
    passive = json.loads(passive_body)
    table_name = _relative(passive['table']['name'])
    _need('/' not in table_name, 'The passive coefficient table must be next to its receipt.')
    _, table_body = _read_source(root, dict(ref=(passive_path.parent / table_name).relative_to(root).as_posix(),
                                          sha256=passive['table']['sha256']))
    add('passive_table', 'inputs/passive-rates.csv', table_body, table_body)
    portable_passive = _pick(passive, PASSIVE_FIELDS)
    portable_passive['table']['name'] = 'passive-rates.csv'
    bindings['passive_rates'] = add('passive_rates', 'inputs/passive-rates.json', _encoded(portable_passive), passive_body,
        'Original initialized-rate receipt fields and adjacent table; commands, local paths and runtime statistics omitted.', passive['kind'])
    portable_profile = _pick(profile, ('kind', 'title', 'source_model', 'scope'))
    if profile['source_model'] == 'mixed_single_photon':
        portable_profile.update(_pick(profile, ('line_weights', 'weight_measure', 'spatial_scope', 'unsupported')))
    portable_profile['physical_model'] = dict(_pick(physical, PHYSICAL_FIELDS), physical_inputs=bindings)
    portable_profile['proposal'] = _pick(profile.get('proposal', {}), ('df', 'scale_multiplier', 'permutation_masses', 'atom_proposal_config'))
    continuous = profile.get('proposal', {}).get('continuous_proposal_config')
    if continuous is not None:
        portable_profile['proposal']['continuous_proposal_config'] = _pick(continuous, ('kind', 'base_mass_fraction', 'nonlinear_energy'))
    portable_profile['provenance'] = dict(kind='gegi_source_model_bundle_provenance_v1', source_profile_sha256=_sha(original_profile))
    if profile['source_model'] == 'cs137_single_photon':
        portable_profile['provenance']['existing_exact_cs'] = copy.deepcopy(profile['provenance']['existing_exact_cs'])
    add('profile', 'profile.json', _encoded(portable_profile), original_profile, 'Package-owned relative physical-input bindings.', PROFILE_KIND)
    readme = (f"# {model['description_title']}\n\n"
        f"This separate data bank supplies the declared {model['lines']}-keV single-photon model. "
        'Physical table values, units, line masses and recipe numbers are unchanged. JSON wrappers and their kernel/grid bindings are derived for portability. '
        'The compact coefficient context contains the original recipe, not the old normalization cases.\n\n'
        'Use matching corrected 1000-ns sealed interaction inputs. Both photon orders, absorption/escape branches, original denominators and unknowns remain required. '
        'Source precision and calibrated uncertainty are unresolved. '
        f"{model['unsupported']} "
        'No observed ADC, candidate archive, saved source study, field cache or production result is included.\n\n'
        'The student software and center/direct calibration banks are separate downloads. '
        'BUNDLE.json records source-versus-derived hashes; it does not assert experimental accuracy. '
        'LICENSE retains the project software/documentation terms; physical upstream model/data provenance remains in the packaged records.\n').encode()
    add('description', 'README.md', readme, derivation='Bundle description')
    license_body = _local(root, 'LICENSE').read_bytes()
    add('license', 'LICENSE', license_body, license_body)
    manifest = dict(kind=KIND, schema_version=1, title=profile.get('title', model['title']),
        source_model=profile['source_model'], physical_inputs=11, attachments=1, members=members,
        scope='Explicit physical loader closure only; no recursive ref export, observations or campaigns.')
    manifest['bundle_id'] = _identifier(manifest)
    payload[MANIFEST] = _encoded(manifest)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for member, body in sorted(payload.items()):
            info = zipfile.ZipInfo(member, STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, body, compresslevel=9)
    archive_path = _local(root, archive)
    body = stream.getvalue()
    created = _write_identical(archive_path, body)
    return dict(kind='gegi_source_model_bundle_build_v1', status='built' if created else 'reused_identical',
        bundle_id=manifest['bundle_id'], archive_ref=archive_path.relative_to(root).as_posix(),
        archive_sha256=_sha(body), archive_bytes=len(body), members=len(payload), physical_inputs=11, attachments=1)


def install(root, bundle_ref):
    """Install only hash-bound ordinary members; identical existing files are reused."""
    root = Path(root).resolve()
    archive = _local(root, bundle_ref)
    with zipfile.ZipFile(archive) as bundle:
        infos = bundle.infolist()
        names = [info.filename for info in infos]
        _need(len(names) == len(set(names)) == len({name.casefold() for name in names}), 'Repeated bundle member.')
        for info in infos:
            _relative(info.filename)
            mode = info.external_attr >> 16
            _need(not info.is_dir() and not stat.S_ISLNK(mode), 'Source-model members must be ordinary files.')
        _need(MANIFEST in names, 'Missing physical bundle manifest.')
        manifest = json.loads(bundle.read(MANIFEST))
        _need(manifest.get('kind') == KIND and manifest.get('schema_version') == 1, 'Choose a supported physical model bundle.')
        identifier = manifest['bundle_id']
        _need(re.fullmatch(r'(?:co60|cs137|photon-mixture)-[0-9a-f]{20}', identifier) and identifier == _identifier(manifest), 'Bundle identity differs from its member manifest.')
        records = manifest['members']
        _need(len({row['member'] for row in records}) == len(records)
              and set(names) == {MANIFEST, *(row['member'] for row in records)}, 'Physical bundle members differ from the manifest.')
        payload = {MANIFEST: bundle.read(MANIFEST)}
        for row in records:
            member = _relative(row['member'])
            _need(member in ('profile.json', 'README.md', 'LICENSE') or member.startswith('inputs/'), 'Member is outside the package-owned model layout.')
            body = bundle.read(member)
            _need(len(body) == row['bytes'] and _sha(body) == row['sha256'], 'Physical bundle member hash/size differs: ' + member)
            payload[member] = body
    profile = json.loads(payload['profile.json'])
    _need(profile.get('kind') == PROFILE_KIND and profile.get('source_model') == manifest['source_model'], 'Bundle profile identity differs.')
    _profile_model(profile)
    owned = INPUT_ROOT + '/' + identifier
    bindings = profile['physical_model']['physical_inputs']
    for role, value in bindings.items():
        for binding in (value if role == 'rate_tables' else [value]):
            member = _relative(binding['ref'])
            _need(member in payload and _sha(payload[member]) == binding['sha256'], 'Profile points outside its own exact model members.')
            binding['ref'] = owned + '/' + member
    profile['provenance'].update(bundle_id=identifier, packaged_profile_sha256=_sha(payload['profile.json']))
    profile_ref = PROFILE_ROOT + '/' + identifier + '.json'
    installed_profile = _encoded(profile)
    targets = {owned + '/' + member: body for member, body in payload.items()}
    targets[profile_ref] = installed_profile
    # Detect every known conflict before writing any of this package's files.
    for ref, body in targets.items():
        path = _local(root, ref)
        if path.exists():
            _need(path.is_file() and path.read_bytes() == body, 'Preserve the different existing model file: ' + ref)
    created = False
    for ref, body in targets.items():
        created = _write_identical(_local(root, ref), body) or created
    return dict(kind='gegi_source_model_bundle_install_v1', status='installed' if created else 'reused_identical',
        bundle_id=identifier, profile_id=_sha(installed_profile), profile_ref=profile_ref,
        title=profile.get('title', identifier), source_model=profile['source_model'],
        physical_inputs=manifest['physical_inputs'], attachments=manifest.get('attachments', 0), members=len(payload))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest='action', required=True)
    create = commands.add_parser('build')
    create.add_argument('--profile', required=True)
    create.add_argument('--archive', required=True)
    register = commands.add_parser('install')
    register.add_argument('--bundle', required=True)
    args = parser.parse_args()
    result = build(args.root, args.profile, args.archive) if args.action == 'build' else install(args.root, args.bundle)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
