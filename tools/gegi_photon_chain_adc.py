"""Explicit fixed-chain conditional ADC factor on one original full context.

Only the score command evaluates this new factor. Importing or registering a
saved artifact never samples, scores, launches native work or chooses a chain.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_candidate_storage as candidates
import gegi_photon_chain_response as response
import scenario_workflow as W

KIND = 'gegi_fixed_photon_chain_adc_factor_v1'
DECLARATION_KIND = KIND+'_declaration'
SCOPE = ('One fixed independently declared photon chain, onset and original full34-channel ADC '
    'context. Its complete known mean is included on pre and post frames; only the declared '
    'residual homogeneous state is marginalized. Physical density, source/line/onset/N/order '
    'priors and weights remain metadata and are not multiplied or normalized here. This is '
    'not a source posterior, selected-source ratio, group likelihood, event recovery or '
    'validated accuracy/uncertainty. Missing native/observations and unresolved quadrature remain unknown.')


def _binding(root, path):
    return {'ref':path.relative_to(root).as_posix(),'sha256':W.sha(path)}


def _bound(root, item, files):
    path = W.safe_path(root,item['ref'])
    W.require(path.is_file() and W.sha(path)==item['sha256'],'An original ADC input is absent or changed: '+item['ref'])
    W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting input hashes for one ADC path.')
    files[item['ref']] = deepcopy(item)
    return path


def _observation(root, declaration, files):
    """Use the existing candidate full-context reader; never evaluate its selector."""
    item = declaration['full_context_prepared'];path = _bound(root,item,files);prepared = W.read(path)
    tid = declaration['original_trigger_id']
    W.require(prepared.get('kind')=='gegi_full_context_latent_integral_v1' and
              prepared['original_trigger_id']==tid and declaration['onset_support_ns']==prepared['onset_support_ns'],
              'Use the same original ID and original full-context conditioning support.')
    archive_binding = prepared['original_archive'];archive = _bound(root,archive_binding,files)
    observed_binding = {'ref':(path.parent/'observed-context.npz').relative_to(root).as_posix(),
                        'sha256':prepared['artifacts']['observed-context.npz']}
    with np.load(_bound(root,observed_binding,files),allow_pickle=False) as arrays:
        codes,times = arrays['codes'].copy(),arrays['times_ns'].copy()
    plan_ref = prepared['prefix_ref']+'/plan.json'
    matches = [entry for entry in prepared['input_bindings'] if entry['ref']==plan_ref]
    W.require(len(matches)==1,'The full ADC context requires its exact original native/channel plan.')
    plan = W.read(_bound(root,matches[0],files));channels = plan['native_channels']
    ready_ref = prepared['prefix_ref']+'/native-ready.json'
    ready_binding = next(entry for entry in prepared['input_bindings'] if entry['ref']==ready_ref)
    ready = W.read(_bound(root,ready_binding,files))
    W.require(prepared['native_response_identity']==plan['native_response_identity'] and ready['channels']==channels and
              [row['id'] for row in channels]==list(response.digital.CONTACT_IDS),
              'Retain the exact all34 original channel and native response identities.')
    for module in (response.digital,response.pulse):
        ref='tools/'+Path(module.__file__).name
        W.require(prepared['source_sha256'][ref]==W.sha(module.__file__),
                  'The original ADC/pulse operator differs from this fixed-chain response: '+ref)
    record = candidates.load_candidate(archive,tid);metadata = deepcopy(record['context'])
    clock = (np.arange(metadata['first_sample_index'],metadata['stop_sample_index'])*metadata['sample_period_ns']+
             metadata['adc_phase_ns']-record['trigger_time_ns'])
    W.require(record['decision']=='candidate' and np.array_equal(codes,np.asarray(metadata['adc_codes'])) and
              np.array_equal(times,clock) and times.tolist()==prepared['sample_time_from_trigger_ns'] and
              list(codes.shape)==prepared['measurement_contract']['full_shape'] and codes.shape[0]==34,
              'Keep every original full ADC code and its exact pre/post clock without cropping, gain or baseline subtraction.')
    pre = np.flatnonzero(times<declaration['onset_support_ns'][0])
    W.require(pre.tolist()==prepared['measurement_contract']['pre_signal_indices'],
              'Preserve the exact original conditioning frames; onset support is not a chain-onset prior.')
    anchor = int(round((record['trigger_time_ns']-metadata['adc_phase_ns'])/metadata['sample_period_ns']))
    W.require(anchor*metadata['sample_period_ns']+metadata['adc_phase_ns']==record['trigger_time_ns'],
              'Bind the original integer trigger anchor on its original absolute sample clock.')
    with closing(candidates._open_readonly(archive)) as db:
        hashes = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?',(tid,)).fetchone()
    W.require(hashes is not None,'The original ADC/context record hashes are unavailable.')
    metadata['adc_codes'] = metadata['adc_codes'].tolist()
    identity = {'original_trigger_id':tid,'full_context_prepared':deepcopy(item),'archive':deepcopy(archive_binding),
        'observed_context':observed_binding,'native_plan':matches[0],'native_ready':ready_binding,
        'original_archive_adc_sha256':hashes[0],'original_archive_record_sha256':hashes[1],
        'trigger_time_ns':record['trigger_time_ns'],'anchor_index':anchor,'full_shape':list(codes.shape),
        'sample_times_from_trigger_ns':times.tolist(),'sample_times_from_trigger_ns_sha256':response._array_sha(times),
        'absolute_sample_times_ns_sha256':response._array_sha(times+record['trigger_time_ns']),
        'pre_indices':pre.tolist(),'pre_times_from_trigger_ns':times[pre].tolist(),
        'context_metadata_sha256':W.digest(metadata),
        'context_covariates':{key:deepcopy(value) for key,value in metadata.items() if key!='adc_codes'},
        'original_observation_identity':deepcopy(plan['observation']),
        'native_response_identity':deepcopy(prepared['native_response_identity']),'native_channels':deepcopy(channels),
        'original_measurement_contract':deepcopy(prepared['measurement_contract'])}
    return identity,metadata,codes,times


def score(root, declaration_path, output):
    """Score only the explicitly bound chain/context; no prior/density is applied."""
    root,declaration_path,output = (Path(path).resolve() for path in (root,declaration_path,output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local','Keep the declared fixed-chain factor in this existing project.')
    item = _binding(root,declaration_path);declaration = W.read(declaration_path)
    W.require(declaration.get('kind')==DECLARATION_KIND and type(declaration['original_trigger_id']) is int and
              declaration['original_trigger_id']>0 and
              type(declaration['first_interaction_onset_absolute_ns']) in (int,float) and
              math.isfinite(declaration['first_interaction_onset_absolute_ns']) and
              len(declaration['onset_support_ns'])==2 and
              all(type(value) in (int,float) and math.isfinite(value) for value in declaration['onset_support_ns']) and
              declaration['onset_support_ns'][0]<declaration['onset_support_ns'][1] and
              len(declaration['quadrature_orders'])>=2 and
              all(type(value) is int and value>0 for value in declaration['quadrature_orders']) and
              all(b>a for a,b in zip(declaration['quadrature_orders'],declaration['quadrature_orders'][1:])) and
              type(declaration['quadrature_log_tolerance']) in (int,float) and
              math.isfinite(declaration['quadrature_log_tolerance']) and declaration['quadrature_log_tolerance']>0,
              'Declare the fixed original ID/onset, original support and increasing quadrature orders/positive tolerance.')
    result_path = output/'result.json'
    if result_path.exists():
        saved = W.read(result_path)
        W.require(saved['kind']==KIND and saved['declaration']==item,'Preserve a different saved fixed-chain factor.')
        if saved['arrays'] is not None:_bound(root,saved['arrays'],{})
        return {'kind':KIND,'status':saved['status'],'result':_binding(root,result_path),'reused_saved_factor':True}
    W.require(not output.exists() or not any(output.iterdir()),'Preserve partial/old factors; use a new declared output root.')
    files = {item['ref']:item};observation=receipt=conditional=contract=history=mean=None;arrays_binding=None
    status='unknown_original_full_adc_context';unavailable=[];codes=times=metadata=None
    try:
        observation,metadata,codes,times = _observation(root,declaration,files)
    except (OSError,ValueError,W.ControlError,KeyError,StopIteration) as error:
        unavailable.append({'status':'unknown_original_full_adc_context','error_type':type(error).__name__,'reason':str(error)})
    if observation is not None:
        with response.ChainResponseReader(root,declaration['native_complete'],observation['native_response_identity'],
                                          observation['native_channels']) as reader:
            receipt,mean = reader.sample(times,trigger_time_ns=observation['trigger_time_ns'],
                first_interaction_onset_absolute_ns=declaration['first_interaction_onset_absolute_ns'])
            if reader.prepared is not None:history=deepcopy(reader.prepared['history'])
            context = response.ChainHistoryContext(receipt,mean,metadata,onset_support_ns=declaration['onset_support_ns'],
                quadrature_orders=tuple(declaration['quadrature_orders']),
                quadrature_log_tolerance=declaration['quadrature_log_tolerance'])
            conditional = context.log_likelihood();contract = context.contract;status = conditional['status']
            unavailable.extend(deepcopy(receipt['unavailable_components']))
            for entry in receipt['input_bindings']:
                W.require(entry['ref'] not in files or files[entry['ref']]==entry,'Conflicting native/ADC input hashes.')
                files[entry['ref']]=entry
    output.mkdir(parents=True,exist_ok=True)
    if observation is not None:
        arrays = {'codes':codes,'times_from_trigger_ns':times,
            'absolute_sample_times_ns':times+observation['trigger_time_ns'],
            'context_metadata_utf8':np.frombuffer(W.encoded(metadata),dtype=np.uint8)}
        if mean is not None:arrays['mean_V']=mean
        with (output/'arrays.npz').open('xb') as stream:np.savez_compressed(stream,**arrays)
        arrays_binding = _binding(root,output/'arrays.npz')
    modules = (response,candidates,response.admission,response.digital,response.storage,response.pulse,W)
    sources = {'tools/'+Path(module.__file__).name:W.sha(module.__file__) for module in modules}
    sources['tools/'+Path(__file__).name]=W.sha(__file__)
    # These are the actual lazy conditional-engine implementations, not a new solver.
    for name in ('gegi_known_history_context.py','gegi_candidate_adc_window.py','gegi_adc_measurement_kernel.py',
                 'gegi_conditional_adc_selector.py'):
        sources['tools/'+name]=W.sha(root/'tools'/name)
    result = {'kind':KIND,'status':status,'declaration':item,
        'original_trigger_id':declaration['original_trigger_id'],'full_context_prepared':declaration['full_context_prepared'],
        'native_complete':declaration['native_complete'],
        'first_interaction_onset_absolute_ns':declaration['first_interaction_onset_absolute_ns'],
        'onset_support_ns':declaration['onset_support_ns'],'quadrature_orders':declaration['quadrature_orders'],
        'quadrature_log_tolerance':declaration['quadrature_log_tolerance'],
        'observation':observation,'chain_response':receipt,'chain_history_metadata':history,
        'source_mm':None if history is None else deepcopy(history['source_mm']),
        'mean_available':mean is not None,'arrays':arrays_binding,'measurement_contract':contract,
        'conditional_probability':conditional,'log_probability':None if conditional is None else conditional['log_probability'],
        'pre_evidence':{'status':'unknown_pre_evidence','log_scaled_evidence':None} if conditional is None else conditional['pre_evidence'],
        'unavailable_components':unavailable,'physical_density_applied':False,'prior_factors_applied':False,
        'source_ratio_computed':False,'input_bindings':list(files.values()),'source_sha256':sources,
        'numpy_version':np.__version__,'new_transport':0,'new_native':0,'new_noise':0,'new_draws':0,
        'declared_fixed_chain_factors':1,'new_fixed_chain_adc_factors':int(conditional is not None),'scope':SCOPE}
    W.require(_binding(root,declaration_path)==item,'The fixed-chain ADC declaration changed during execution.')
    with result_path.open('xb') as stream:stream.write(W.encoded(result)+b'\n')
    return {'kind':KIND,'status':status,'result':_binding(root,result_path),
        'original_trigger_id':declaration['original_trigger_id'],'mean_available':mean is not None,
        'new_native':0,'new_noise':0,'source_ratio_computed':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=('score',))
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(score(args.root,args.declaration,args.output),allow_nan=False))


if __name__=='__main__':
    main()
