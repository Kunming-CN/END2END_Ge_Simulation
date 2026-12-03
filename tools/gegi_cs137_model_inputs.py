"""Assemble a portable exact-Cs profile from already completed physical inputs."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import io
import json
from pathlib import Path

INCIDENT_KEV = 661.657
OWNED_ROOT = '.local/gegi-source-model-inputs/cs137-661657'


def sha(body):
    return hashlib.sha256(body).hexdigest()


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local(root, ref):
    path = Path(ref)
    path = path if path.is_absolute() else root / path
    path = path.resolve()
    require(path.is_relative_to(root), 'Keep physical inputs inside the project.')
    return path


def assemble(root, shared_profile_ref, exact_ref, output_ref):
    """Copy physical tables and rebind coefficient context; never sample or score."""
    root = Path(root).resolve()
    output = local(root, output_ref)
    owned = root / OWNED_ROOT
    require(output.is_relative_to(owned) and output != owned, 'Choose a new owned exact-Cs input directory.')
    inputs_seen, outputs = {}, {}

    def read(path, expected=None):
        path = local(root, path)
        body = path.read_bytes()
        digest = sha(body)
        require(expected is None or digest == expected, 'A retained physical input changed: ' + path.name)
        stat = path.stat()
        inputs_seen[path.relative_to(root).as_posix()] = dict(sha256=digest, bytes=len(body), mtime_ns=stat.st_mtime_ns)
        return body

    def add(member, body):
        path = output / member
        outputs[member] = body
        return dict(ref=path.relative_to(root).as_posix(), sha256=sha(body))

    profile_path = local(root, shared_profile_ref)
    shared_profile_body = read(profile_path)
    shared = json.loads(shared_profile_body)
    require(shared['kind'] == 'gegi_source_model_input_profile_v1', 'Use the existing physical-input profile.')
    original = shared['physical_model']['physical_inputs']
    exact = local(root, exact_ref)
    kernel_body = read(exact / 'kernel.json')
    kernel = json.loads(kernel_body)
    capture_body = read(exact / 'capture.json', kernel['capture_sha256'])
    capture = json.loads(capture_body)
    request = json.loads(read(exact / 'request.json', capture['request_sha256']))
    support_body = read(exact / 'coefficient-support.json')
    support = json.loads(support_body)
    normal_body = read(exact / 'normalization-six.json')
    normal = json.loads(normal_body)
    require(kernel['kind'] == 'gegi_exact_cs_native_compton_kernel_v1'
            and kernel['incident_energies_keV'] == [INCIDENT_KEV]
            and len(kernel['incident_groups']) == 1 and kernel['incident_groups'][0]['incident_keV'] == INCIDENT_KEV
            and INCIDENT_KEV not in kernel.get('explicit_unrepresented_incident_energies_keV', [])
            and kernel['sample_counts'] == capture['sample_counts'] == [10000, 1000]
            and request['incident_keV'] == INCIDENT_KEV
            and support['kernel_sha256'] == sha(kernel_body)
            and support['exact_incident_anchor_keV'] == INCIDENT_KEV,
            'Use the completed exact 661.657-keV kernel and its matching capture/coefficient provenance.')
    recipe = copy.deepcopy(normal['recipe'])
    require(recipe['line_energies_keV'] == [INCIDENT_KEV]
            and recipe['inputs_sha256']['kernel'] == sha(kernel_body)
            and recipe['inputs_sha256']['support'] == sha(support_body),
            'Use the existing exact-line coefficient recipe; historical 662 keV is distinct.')

    bindings = {}
    for role, member in (('geometry', 'geometry.gdml'), ('grid', 'grid.json'), ('passive_rates', 'passive-rates.json')):
        item = original[role]
        bindings[role] = add('inputs/' + member, read(root / item['ref'], item['sha256']))
    bindings['kernel'] = add('inputs/kernel.json', kernel_body)
    passive = json.loads(outputs['inputs/passive-rates.json'])
    passive_source = local(root, original['passive_rates']['ref']).parent / passive['table']['name']
    passive_body = read(passive_source, passive['table']['sha256'])
    passive_rows = list(csv.DictReader(io.StringIO(passive_body.decode())))
    require(all(any(row['material'] == material and float(row['energy_keV']) == INCIDENT_KEV for row in passive_rows)
                for material in ('G4_Al', 'G4_AIR')), 'The retained passive table must contain the exact Cs line.')
    require(passive['table']['name'] == 'passive-rates.csv', 'Use the portable passive receipt and adjacent table.')
    add('inputs/passive-rates.csv', passive_body)
    bindings['rate_tables'] = []
    exact_anchor = False
    for index, item in enumerate(original['rate_tables']):
        body = read(root / item['ref'], item['sha256'])
        bindings['rate_tables'].append(add(f'inputs/rates-{index}.csv', body))
        exact_anchor |= any(float(row['energy_keV']) == INCIDENT_KEV for row in csv.DictReader(io.StringIO(body.decode())))
    require(exact_anchor, 'The retained Ge coefficient tables must contain the exact Cs incident anchor.')
    basis = recipe['base_rate_basis']
    prior = basis['original_rate_basis']
    expected_rates = {prior['original_rates_sha256'], prior['prior_extension_rates_sha256'],
        prior['measured_extension']['rates_sha256'], basis['new_rate_binding']['rates_sha256'],
        *(row['rates_sha256'] for row in recipe['rate_extensions'])}
    require({item['sha256'] for item in bindings['rate_tables']} == expected_rates,
            'The retained coefficient recipe names another set of initialized tables.')
    recipe['inputs_sha256']['kernel'] = bindings['kernel']['sha256']
    recipe['trial_grid_sha256'] = bindings['grid']['sha256']
    recipe['base_rate_basis']['trial_plan_sha256'] = bindings['grid']['sha256']
    compact = dict(kind='gegi_coefficient_input_context_v1', recipe=recipe,
        scope='Exact 661.657-keV coefficient context reused from the completed Cs calculation. Complete recipe values are retained with portable grid/kernel bindings. No normalization cases, observed ADCs or source search are included.')
    bindings['normalization'] = add('inputs/coefficient-context.json', encoded(compact))
    physical = {key: copy.deepcopy(value) for key, value in shared['physical_model'].items() if key != 'physical_inputs'}
    physical.update(incident_lines_keV=[INCIDENT_KEV], line_masses=[1.], physical_inputs=bindings)
    provenance = dict(kernel_sha256=sha(kernel_body), capture_sha256=sha(capture_body),
        capture_status=capture.get('status'), original_native_returncode=capture.get('original_native_returncode'),
        preserved_failure_sha256=capture.get('preserved_failure_sha256'),
        original_failure=capture.get('failure'), samples_sha256=capture['samples_sha256'],
        sample_counts=kernel['sample_counts'], development_counts=kernel['development_counts'],
        heldout_counts=kernel['heldout_counts'], native_seeds=kernel['native_seed_by_model_and_energy'],
        geant4_version=kernel['native_metadata']['geant4_version'], native_data_version=request['native_data_version'],
        coefficient_support_sha256=sha(support_body), original_coefficient_recipe_sha256=sha(normal_body),
        new_native_samples=0, new_coefficient_queries=0)
    profile = dict(kind='gegi_source_model_input_profile_v1', source_model='cs137_single_photon',
        title='Corrected GeGI: exact Cs-137 661.657-keV single-photon model', physical_model=physical,
        proposal=copy.deepcopy(shared['proposal']),
        provenance=dict(kind='gegi_reused_exact_cs_input_profile_provenance_v1',
                        shared_coefficient_profile_sha256=sha(shared_profile_body), existing_exact_cs=provenance),
        scope='Exact 661.657-keV single-photon conditional model with both absorption/escape branches and original unknown accounting. Reuses the completed direct Geant4 Compton kernel and initialized Ge/Al/air coefficients; historical 662 keV remains separate. Matching corrected 1000-ns interaction inputs are required. Source precision, experiment agreement and calibrated uncertainty remain unresolved. No observed candidate, source point or numerical-shape reuse is included.')
    add('profile.json', encoded(profile))
    for member, body in outputs.items():
        path = output / member
        require(not path.exists() or path.read_bytes() == body, 'Preserve the different existing exact-Cs output: ' + member)
    for member, body in outputs.items():
        path = output / member
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(body)
    receipt = dict(kind='gegi_reused_exact_cs_model_inputs_v1', status='assembled_reused_physical_inputs',
        profile=dict(ref=(output / 'profile.json').relative_to(root).as_posix(), sha256=sha(outputs['profile.json'])),
        original_inputs=inputs_seen, existing_exact_cs=provenance,
        output_members={member: dict(sha256=sha(body), bytes=len(body)) for member, body in outputs.items()},
        producer=dict(ref='tools/gegi_cs137_model_inputs.py', sha256=sha(Path(__file__).read_bytes())),
        new_native_samples=0, new_coefficient_queries=0, scientific_outputs_recomputed=False)
    complete = output / 'COMPLETE.json'
    body = encoded(receipt)
    require(not complete.exists() or complete.read_bytes() == body, 'Preserve the existing exact-Cs assembly receipt.')
    if not complete.exists():
        with complete.open('xb') as stream:
            stream.write(body)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--shared-profile', required=True)
    parser.add_argument('--exact-input', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    receipt = assemble(args.root, args.shared_profile, args.exact_input, args.output)
    print(json.dumps({key: receipt[key] for key in ('status', 'profile', 'new_native_samples', 'new_coefficient_queries')}, indent=2))


if __name__ == '__main__':
    main()
