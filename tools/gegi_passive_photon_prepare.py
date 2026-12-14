"""Prepare a declared direct or once-scattered photon chain, without transport.

The original experiment supplies authenticated Ge coefficient tables, not an
empirical first-scatter kernel for this distinct free-electron model. Missing
exact energies remain unknown and are reported together for a later explicitly
declared coefficient initialization. No initializer or native worker is started.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import gegi_candidate_latent_prepare as contexts
import gegi_passive_chain_geometry as geometry_module
import gegi_passive_chain_rates as rates_module
import gegi_passive_photon_chain as chain
import scenario_workflow as W

KIND = 'gegi_declared_passive_photon_chain_preparation_v1'
DECLARATION_KIND = KIND + '_declaration'
MODEL = 'one_passive_compton_then_active_kn_absorption_chain'
ESCAPE_MODEL = 'one_passive_compton_then_active_kn_directed_escape_chain'
DIRECT_MODEL = 'uncollided_incidence_active_kn_absorption_chain'
DIRECT_ESCAPE_MODEL = 'uncollided_incidence_active_kn_directed_escape_chain'
SCOPE = ('One caller-declared isotropic photon, passive Al/air scatter and ordered '
    'active Ge chain ending in absorption. Initialized total interaction rates '
    'are combined with normalized unpolarized free-electron KN angles and local '
    'point deposits as an explicitly distinct nominal approximation. No empirical '
    'first-atom kernel, complete passive-scatter multiplicity, charged-secondary '
    'transport, Livermore final-state equivalence, cascade, observed-event '
    'reconstruction or source inference is established.')


def prepare(root, declaration_path, output):
    root, declaration_path, output = map(lambda p: Path(p).resolve(),
                                        (root, declaration_path, output))
    W.require(root == W.ROOT and declaration_path.is_relative_to(root) and
        output.is_relative_to(root / '.local') and not output.exists(),
        'Use the existing project and a new local artifact; preserve original science.')
    bindings = {}

    def bind(item):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'},
                  'Bind each physical input by exact ref/SHA256.')
        path = W.safe_path(root, item['ref'])
        W.require(path.is_file() and W.sha(path) == item['sha256'],
                  'A declared passive-chain input changed: ' + item['ref'])
        W.require(item['ref'] not in bindings or bindings[item['ref']] == item,
                  'One physical input has conflicting identities.')
        bindings[item['ref']] = deepcopy(item)
        return path

    declaration_binding = {'ref': declaration_path.relative_to(root).as_posix(),
                           'sha256': W.sha(declaration_path)}
    declaration = W.read(bind(declaration_binding))
    branch = declaration.get('branch')
    escape = branch == 'escape'
    direct = declaration['passive_mm'] is None
    absorption_model = DIRECT_MODEL if direct else MODEL
    escape_model = DIRECT_ESCAPE_MODEL if direct else ESCAPE_MODEL
    W.require(declaration.get('kind') == DECLARATION_KIND and
        ((branch == 'absorption' and declaration.get('source_model') == absorption_model
          and 'escape_direction' not in declaration) or
         (escape and declaration.get('source_model') == escape_model and
          type(declaration.get('escape_direction')) is list and len(declaration['escape_direction']) == 3
          and all(type(x) in (int, float) for x in declaration['escape_direction']))),
        'Declare absorption without an exit direction or directed escape with a unit world vector.')
    W.require(all(type(declaration[key]) is str and declaration[key]
                  for key in ('source_id', 'history_id')),
              'Keep explicit source and physical-history identities.')
    experiment = W.read(bind(declaration['physical_context_experiment']))
    W.require(experiment.get('kind') == contexts.EXPERIMENT_KIND and
        declaration['geometry'] == experiment['physical_inputs']['geometry'],
        'Bind the physical-input experiment and its actual canonical geometry.')
    ge_tables = experiment['physical_inputs']['rate_tables']
    W.require(type(ge_tables) is list and ge_tables,
              'Retain every declared original Ge rate table.')
    for item in ge_tables:
        bind(item)
    bind(declaration['geometry'])
    W.require(type(declaration['passive_rates']) is list and declaration['passive_rates'],
              'Explicitly bind every original and supplementary material-rate receipt.')
    for item in declaration['passive_rates']:
        bind(item)
    request = W.read(bind(declaration['native_request']))
    model = {'ref': request['model_ref'], 'sha256': request['model_sha256']}
    bind(model)
    geometry = geometry_module.CanonicalMaterialPaths(root, declaration['geometry'])
    rates = rates_module.ExactMaterialRates(root, geometry_binding=declaration['geometry'],
        passive_receipts=declaration['passive_rates'], ge_table_bindings=ge_tables)
    incidence = None
    if 'incidence_prepared' in declaration:
        prior = W.read(bind(declaration['incidence_prepared']))
        W.require(escape and prior['kind'] == KIND and prior['source_model'] == absorption_model
                  and prior['branch'] == 'absorption' and prior['status'] == 'known_chain_density'
                  and all(prior[key] == declaration[key] for key in ('geometry', 'source_id', 'source_mm',
                      'physical_context_experiment', 'incident_keV', 'passive_mm', 'active_vertices_mm'))
                  and prior['history']['history_id'] != declaration['history_id']
                  and prior['history']['ledger'] == prior['evaluation']['absorption_ledger'],
                  'Bind a known absorption preparation at the same physical incidence and use a new history ID.')
        for item in prior['input_bindings']:
            bind(item)
        incidence = prior['evaluation']
    evaluation = chain.evaluate(geometry=geometry, source_mm=declaration['source_mm'],
        passive_mm=declaration['passive_mm'], active_vertices_mm=declaration['active_vertices_mm'],
        incident_keV=declaration['incident_keV'], rate_at=rates.rate_at, rate_identity=rates.identity,
        escape_direction=declaration.get('escape_direction'), saved_incidence=incidence)
    history = chain.canonical_history(evaluation, history_id=declaration['history_id'],
                                      source_id=declaration['source_id'])
    try:
        native = chain.native_group(history, event_id=declaration['event_id'],
            group_id=declaration['group_id'], horizon_ns=declaration['horizon_ns'],
            geometry_binding=declaration['geometry'], native_request=request)
    except W.ControlError as error:
        native = {'kind': chain.DIRECT_KIND+'_native_adapter' if direct else chain.NATIVE_KIND,
                  'status': 'unsupported_native_coordinate_identity',
                  'reason': str(error), 'native_requestable': False, 'group': None}
    # Include the nested material table and actual geometry/model proof bindings.
    for item in contexts.flat_bindings(geometry.identity, rates.identity, native):
        bind(item)
    modules = (geometry_module, geometry_module.passive, rates_module, chain,
               chain.photon, chain.kinematics, chain.vertex, chain.bridge,
               chain.bridge.storage, chain.bridge.pulse, contexts, W)
    sources = {Path(module.__file__).resolve().relative_to(root).as_posix(): W.sha(module.__file__)
               for module in modules}
    sources[Path(__file__).resolve().relative_to(root).as_posix()] = W.sha(__file__)
    sources['transport/gegi_geometry.py'] = W.sha(root / 'transport/gegi_geometry.py')
    sources['tools/gegi_imaging.py'] = W.sha(root / 'tools/gegi_imaging.py')
    result = {'kind': KIND, 'status': history['status'], 'declaration': declaration_binding,
        'source_model': declaration['source_model'], 'source_mm': deepcopy(declaration['source_mm']),
        'source_id': declaration['source_id'], 'incident_keV': declaration['incident_keV'],
        'passive_mm': deepcopy(declaration['passive_mm']),
        'active_vertices_mm': deepcopy(declaration['active_vertices_mm']),
        'vertex_count': evaluation['vertex_count'], 'branch': branch,
        'physical_context_experiment': deepcopy(declaration['physical_context_experiment']),
        'ge_table_bindings': deepcopy(ge_tables), 'passive_rates': deepcopy(declaration['passive_rates']),
        'geometry': deepcopy(declaration['geometry']), 'geometry_identity': deepcopy(geometry.identity),
        'rate_identity': deepcopy(rates.identity), 'native_request': deepcopy(declaration['native_request']),
        'native_model': model, 'horizon_ns': declaration['horizon_ns'],
        'evaluation': evaluation, 'history': history, 'native_input': native,
        'input_bindings': list(bindings.values()), 'source_sha256': sources,
        'new_transport': 0, 'new_native': 0, 'new_adc': 0, 'new_random_draws': 0,
        'scope': chain.DIRECT_SCOPE if direct else chain.ESCAPE_SCOPE if escape else SCOPE}
    if escape:
        result['escape_direction'] = deepcopy(declaration['escape_direction'])
    if incidence is not None:
        result['incidence_prepared'] = deepcopy(declaration['incidence_prepared'])
    W.require(W.sha(declaration_path) == declaration_binding['sha256'],
              'The declared physical chain changed during preparation.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as stream:
        stream.write(W.encoded(result) + b'\n')
    return {'kind': KIND, 'status': result['status'],
        'artifact': {'ref': output.relative_to(root).as_posix(), 'sha256': W.sha(output)},
        'vertex_count': result['vertex_count'], 'native_input_status': native['status'],
        'missing_material_energies': evaluation.get('missing_material_energies', []),
        'native_started': False, 'transport_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
