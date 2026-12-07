"""Prepare one explicitly ordered photon chain using existing physical inputs.

No native worker, transport, ADC, sampling, source choice or order search runs.
The bound old experiment supplies only initialized physical input tables; this
declaration supplies the source, line, every ordered vertex and native identity.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_latent_prepare as context_loader
import gegi_photon_chain_density as chain
import scenario_workflow as W

KIND = 'gegi_ordered_photon_chain_preparation_v1'
DECLARATION_KIND = KIND+'_declaration'
MODEL = 'fixed_order_empirical_first_kn_single_photon_chain'
SCOPE = ('One explicitly fixed source/line/ordered finite photon chain and first empirical atom, '
    'using the bound existing physical tables and actual native coordinate identity. This is '
    'density/history/native-group preparation only: no N/order prior or mixture, complete nuclear '
    'decay, ADC likelihood, event recovery, source selection or accuracy is supplied.')


def _binding(root, path):
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _bound(root, binding):
    path = W.safe_path(root, binding['ref'])
    W.require(W.sha(path)==binding['sha256'], 'A declared chain input changed: '+binding['ref'])
    return path


def prepare(root, declaration_path, output):
    """Write one independent JSON artifact; evaluate only this declared chain."""
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and
              output.is_relative_to(root/'.local') and not output.exists(),
              'Use the existing project and a new local chain artifact; preserve earlier outputs.')
    declaration_binding = _binding(root, declaration_path); declaration = W.read(declaration_path)
    W.require(declaration.get('kind')==DECLARATION_KIND and declaration['branch'] in ('absorption','escape') and
              all(type(declaration[key]) is str and declaration[key] for key in ('source_id','history_id')) and
              all(type(declaration[key]) is int and declaration[key]>=0 for key in ('atom_index','event_id','group_id')) and
              type(declaration['azimuth_samples']) is int and declaration['azimuth_samples']>0 and
              type(declaration['horizon_ns']) in (int,float) and math.isfinite(declaration['horizon_ns']) and
              declaration['horizon_ns']>0,
              'Explicitly declare the branch, source/history/native IDs, atom, quadrature count and full native horizon.')
    source = np.asarray(declaration['source_mm'], dtype=float)
    vertices = np.asarray(declaration['vertices_mm'], dtype=float)
    W.require(source.shape==(3,) and np.isfinite(source).all() and vertices.ndim==2 and
              vertices.shape[1]==3 and len(vertices)>=2 and np.isfinite(vertices).all() and
              type(declaration['incident_keV']) in (int,float) and math.isfinite(declaration['incident_keV']) and
              declaration['incident_keV']>0 and
              (declaration['branch']!='escape' or 'last_deposit_keV' in declaration),
              'Declare finite canonical XYZ vertices, a positive line and an explicit terminal escape deposit when requested.')
    experiment = W.read(_bound(root,declaration['physical_context_experiment']))
    W.require(experiment.get('kind')==context_loader.EXPERIMENT_KIND and
              declaration['geometry']==experiment['physical_inputs']['geometry'],
              'Bind a complete existing physical-input experiment and its exact canonical geometry.')
    inputs = context_loader.flat_bindings(declaration_binding,declaration['physical_context_experiment'],
        experiment['physical_inputs'],declaration['geometry'],declaration['native_request'])
    for item in inputs: _bound(root,item)
    request = W.read(_bound(root,declaration['native_request']))
    model_binding = {'ref':request['model_ref'],'sha256':request['model_sha256']}
    _bound(root,model_binding)
    # Only these context fields are consumed. No fit, old ADC, RNG or proposal is loaded.
    context_spec = {'physical_inputs':deepcopy(experiment['physical_inputs']),
        'source_mm':source.tolist(),'incident_lines_keV':[declaration['incident_keV']]}
    context = context_loader.load_physical_context(context_spec)
    evaluation = chain.evaluate(crystal=context['crystal'],source_mm=source,vertices_mm=vertices,
        incident_keV=declaration['incident_keV'],kernel=context['kernel'],atom_index=declaration['atom_index'],
        rate_at=context['rate_at'],outgoing_total=context['outgoing_total'],
        coefficient_support_keV=context['coefficient_support_keV'],
        last_deposit_keV=declaration.get('last_deposit_keV') if declaration['branch']=='escape' else None,
        source_model=context['source_model'],azimuth_samples=declaration['azimuth_samples'],
        angular_model=context['angular_models'][declaration['incident_keV']])
    history = chain.canonical_history(evaluation,branch=declaration['branch'],
        history_id=declaration['history_id'],source_id=declaration['source_id'])
    W.require(history['clock']['interaction_offsets_ns'][-1]<=declaration['horizon_ns'],
              'The explicitly declared native horizon must cover every chain vertex without truncation.')
    try:
        native = chain.native_group(history,event_id=declaration['event_id'],group_id=declaration['group_id'],
            horizon_ns=declaration['horizon_ns'],geometry_binding=declaration['geometry'],native_request=request)
    except W.ControlError as error:
        # A failed coordinate/model proof is an unsupported native input, never an identity fallback.
        native = {'kind':chain.NATIVE_KIND,'status':'unsupported_native_coordinate_identity',
            'reason':str(error),'group':None,'native_requestable':False}
    inputs = context_loader.flat_bindings(inputs,model_binding,native)
    for item in inputs: _bound(root,item)
    paths = [Path(__file__),Path(chain.__file__),Path(context_loader.__file__),Path(chain.bridge.__file__),
        Path(W.__file__),*(Path(path) for path in context['producer_paths'])]
    sources = {path.resolve().relative_to(root).as_posix():W.sha(path) for path in paths}
    result = {'kind':KIND,'status':history['status'],'declaration':declaration_binding,
        'source_model':MODEL,'source_mm':source.tolist(),'source_id':declaration['source_id'],
        'incident_keV':declaration['incident_keV'],'vertex_count':len(vertices),
        'ordered_vertices_mm':vertices.tolist(),'branch':declaration['branch'],'atom_index':declaration['atom_index'],
        'physical_context_experiment':deepcopy(declaration['physical_context_experiment']),
        'physical_inputs':deepcopy(experiment['physical_inputs']),
        'physical_context':{'base_rate_basis':context['basis'],'source_response':context['source_description'],
                            'coefficient_support_keV':list(context['coefficient_support_keV'])},
        'geometry':deepcopy(declaration['geometry']),'native_request':deepcopy(declaration['native_request']),
        'native_model':model_binding,'horizon_ns':declaration['horizon_ns'],
        'evaluation':evaluation,'history':history,'native_input':native,
        'input_bindings':inputs,'source_sha256':sources,'numpy_version':np.__version__,
        'new_transport':0,'new_native':0,'new_adc':0,'new_random_draws':0,'scope':SCOPE}
    W.require(_binding(root,declaration_path)==declaration_binding,'The chain declaration changed during preparation.')
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as stream: stream.write(W.encoded(result)+b'\n')
    return {'kind':KIND,'status':result['status'],'artifact':_binding(root,output),
        'vertex_count':len(vertices),'native_input_status':native['status'],
        'native_started':False,'transport_started':False,'adc_started':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('prepare',))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.root,args.declaration,args.output),allow_nan=False))


if __name__=='__main__':
    main()
