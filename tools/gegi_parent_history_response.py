"""All-contact responses to complete correlated source-parent histories.

Use records admitted by gegi_empirical_parent_history.load_measure/iter_atoms.
An entire parent, including every delayed drift group, is one trial. This
module starts no worker. Scoring/drawing occur only through explicit calls.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_calibration_admission as admission
import gegi_conditional_adc_selector as selector_module
import gegi_digital_readout as digital
import gegi_empirical_parent_history as measure_module
import gegi_event_store as storage
import gegi_full_context_selection_mass as selection_module
import gegi_known_history_context as known
import gegi_pulse_stream as pulse
import scenario_workflow as W

KIND = 'gegi_correlated_parent_history_response_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_correlated_parent_history_adc_target_v1'
SCOPE = ('One complete, independently declared source parent is one correlated trial. All saved native '
    'groups are superposed on one absolute clock before noise/ADC; internal group deposit times are '
    'unchanged. A zero-deposit atom retains positive parent prior and is evaluated as actual zero input. '
    'Missing association or any failed native group makes the complete parent response unknown. No '
    'independent-photon factorization, cross-parent superposition, arrival/rate law, observed-event truth '
    'selection, experimental validation or source uncertainty is supplied. Native group physics and the '
    'existing linear electronics are retained; inter-group carrier interactions are not recomputed.')


class ParentResponseUnavailable(ValueError):
    """A declared full-parent native response cannot currently be supplied."""


def _need(condition, message):
    if not condition:
        raise ParentResponseUnavailable(message)


def _finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def _producers():
    return {'tools/'+Path(module.__file__).name:W.sha(module.__file__)
            for module in (pulse,digital,storage,admission,known,selector_module,selection_module)} | {
                'tools/'+Path(__file__).name:W.sha(__file__)}


class ParentResponseReader:
    """Read sealed groups once per explicit library-reader lifetime, read-only."""
    def __init__(self, root, library_binding, native_response_identity, channels):
        self.root=Path(root).resolve();self.library_binding=deepcopy(library_binding)
        self.native_identity=deepcopy(native_response_identity);self.channels=deepcopy(channels)
        self.files={};self.documents={};self.stores={}
        self.library=self._read(library_binding)
        W.require(self.library.get('kind')==measure_module.LIBRARY_KIND and
            self.library.get('role')==measure_module.ROLE and self.library.get('selection')==measure_module.SELECTION and
            type(self.library.get('initial_parent_count')) is int and self.library['initial_parent_count']>0,
            'Use an explicitly independent full source-parent library, not observed candidate-derived priors.')
        W.require([row['id'] for row in self.channels]==list(digital.CONTACT_IDS),
                  'Retain the exact original all34 native channel order.')

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()

    def close(self):
        for store in self.stores.values():store.close()
        self.stores.clear()

    def _bound(self,item):
        _need(type(item) is dict and set(item)=={'ref','sha256'},'Bind original native/library files by exact ref and SHA256.')
        path=W.safe_path(self.root,item['ref']);key=item['ref']
        if key not in self.files:
            _need(path.is_file() and W.sha(path)==item['sha256'],'A bound parent input is absent or changed: '+key)
            self.files[key]=deepcopy(item)
        else:
            _need(self.files[key]==item,'One parent input path has conflicting hashes.')
        return path

    def _read(self,item):
        path=self._bound(item)
        if item['ref'] not in self.documents:self.documents[item['ref']]=W.read(path)
        return self.documents[item['ref']]

    def _group(self,group):
        binding=group['native_binding']
        _need(binding is not None,'This original parent group has no declared native association.')
        _need(set(binding)=={'native_store','native_request','native_ready','event_id','group_id','input_sha256'},
              'Retain the complete original native group binding.')
        request=self._read(binding['native_request']);ready=self._read(binding['native_ready'])
        actual=admission.native_response_identity(request,field_precision_bits=ready['fields']['precision_bits'])
        _need(actual==self.native_identity and ready['channels']==self.channels and
            ready['request_sha256']==binding['native_request']['sha256'] and
            ready['field_cache_sha256']==actual['field_cache_sha256'] and
            ready['fields']['drift_precision_bits']==actual['drift_precision_bits'] and
            ready['native_boundary_policy']['analytic_semiconductor_boundary']==actual['analytic_semiconductor_boundary'] and
            all(ready['source_code_sha256'].get(key)==value for key,value in actual['source_sha256'].items()),
            'An original group uses a different detector/field/native arithmetic/channel identity.')
        path=self._bound(binding['native_store'])
        if path not in self.stores:
            store=object.__new__(storage.Store);store.path=path
            store.db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
            try:
                _need(store.db.execute('SELECT 1 FROM completion').fetchone() is not None,
                      'Use a sealed original native store; no competing native worker is started.')
                identity=json.loads(store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()[0])
                _need(identity['identity'].get('request_sha256')==binding['native_request']['sha256'],
                      'The original native store does not bind this exact request.')
            except BaseException:
                store.close();raise
            self.stores[path]=store
        store=self.stores[path];event_id=binding['event_id'];group_id=binding['group_id']
        _need(store.has(event_id,group_id,binding['input_sha256']),'The declared original native event/group is absent.')
        event,signals=store.read(event_id,group_id,with_signals=True)
        original=event['input_group']
        _need(event['event_id']==event_id and original['event_id']==event_id and original['group_id']==group_id and
            event['input_event_sha256']==binding['input_sha256']==storage.sha(storage.encoded(original)),
            'Original native event/group/input bytes changed.')
        _need(group['transport_step_clock']=='parent_relative_ns' and
            group['expected_group_origin_from_parent_ns']==group['onset_from_parent_ns']==original['group_origin_time_ns'] and
            storage.encoded(original['steps'])==storage.encoded(group['expected_transport_steps']),
            'The native group is not the complete original parent deposit partition on its original time/energy/coordinate convention.')
        complete=digital.terminal_contacts_complete(event)
        _need(complete and signals is not None,'Original native group failed or lacks terminal contacts; the whole parent remains unknown.')
        prepared=pulse.prepare_native(signals,self.channels,terminal_complete=True)
        return prepared,{'native_binding':deepcopy(binding),'native_status':event['status'],
            'signed_native_waveforms_sha256':storage.sha(storage.encoded(signals)),
            'original_input_group_sha256':binding['input_sha256'],'terminal_contacts_complete':True,
            'native_last_knot_ns':float(prepared.time_ns[-1])}

    def sample(self,parent_record,times_from_trigger_ns,*,trigger_time_ns,parent_onset_absolute_ns):
        """Return (JSON receipt, complete34-by-N volts or None), with no worker."""
        parent=parent_record;times=np.asarray(times_from_trigger_ns,dtype=float)
        n=self.library['initial_parent_count'];count=parent['prior_count']
        W.require(parent['source_library_binding']==self.library_binding and parent['initial_parent_count']==n and
            type(count) is int and 0<count<=n and _finite(parent['prior_mass']) and parent['prior_mass']==count/n and
            _finite(parent['log_prior_mass']) and times.ndim==1 and len(times)>=3 and np.isfinite(times).all() and
            np.all(np.diff(times)>0.) and _finite(trigger_time_ns) and _finite(parent_onset_absolute_ns),
            'Use an admitted positive-prior parent atom and finite original increasing ADC times/absolute placement.')
        if 'parent_id' in parent:
            pid=parent['parent_id'];source=self.library['source_contract']
            W.require(type(pid) is int and 0<=pid<n and parent['source_parent_identity']==[self.library['library_id'],pid] and
                parent['source_id']==source['id'] and parent['source_position_global_mm']==source['position_global_mm'] and
                parent['record_source']['records']==self.library['records'],
                'Retain the admitted original library/parent/source/record identity; do not select a source from the observed event.')
        else:
            W.require(parent.get('atom_id')=='zero_input_aggregate' and len(parent['parent_ids'])==count and
                len(set(parent['parent_ids']))==count and all(type(pid) is int and 0<=pid<n for pid in parent['parent_ids']),
                'Only the admitted positive zero-input aggregate may replace individual response calls.')
        absolute=times+trigger_time_ns
        W.require(np.isfinite(absolute).all(),'The original absolute ADC sample clock must remain finite.')
        fields=('atom_id','parent_id','parent_ids','source_parent_identity','source_id','source_position_global_mm',
            'parent_origin_absolute_ns','record_source','prior_count','initial_parent_count','prior_mass','log_prior_mass',
            'deposition_status','association_status','response_status')
        identity={'kind':KIND,'source_library_binding':deepcopy(self.library_binding),
            'parent':{key:deepcopy(parent[key]) for key in fields if key in parent},
            'parent_onset_absolute_ns':float(parent_onset_absolute_ns),'trigger_time_ns':float(trigger_time_ns),
            'sample_times_from_trigger_ns':times.tolist(),'sample_times_from_trigger_ns_sha256':known._array_sha(times),
            'absolute_sample_times_ns_sha256':known._array_sha(absolute),'full_shape':[34,len(times)],
            'native_response_identity':deepcopy(self.native_identity),'channels':deepcopy(self.channels),
            'role':'one_complete_correlated_parent_trial','clock':'acquisition_absolute_ns',
            'library_model_contract':deepcopy(self.library['model_contract']),
            'coordinate_transform':deepcopy(self.library['coordinate_transform'])}
        records=[];unavailable=[];total=np.zeros((34,len(times)))
        if parent['association_status']!='complete_transport_parent_association':
            unavailable.append({'status':'unknown_parent_association','reason':'Complete original parent/group association is unavailable.'})
        elif parent['deposition_status']=='zero_deposit':
            W.require(parent['response_status']=='ready_zero_input_parent' and not parent.get('native_groups'),
                      'A true zero-input parent has no native drift groups and keeps its positive source-parent prior.')
        else:
            W.require(parent['deposition_status']=='nonzero_deposit' and parent['native_groups'],
                      'Nonzero parents need all original correlated drift groups.')
            for group in parent['native_groups']:
                row={'original_group_id':group['original_group_id'],'onset_from_parent_ns':group['onset_from_parent_ns']}
                onset=parent_onset_absolute_ns+group['onset_from_parent_ns'];row['applied_onset_absolute_ns']=onset
                try:
                    _need(_finite(onset),'A parent-group absolute onset is not finite.')
                    prepared,receipt=self._group(group);row.update(receipt,status='available_parent_group')
                    active=absolute>=onset
                    total[:,active]+=pulse._sample_pulse(prepared,absolute[active]-onset)
                except (ParentResponseUnavailable,OSError,sqlite3.Error,ValueError,W.ControlError) as error:
                    row.update(status='unknown_parent_group',reason=str(error));unavailable.append(deepcopy(row))
                records.append(row)
        status='unknown_parent_response' if unavailable else ('available_zero_input_response' if
            parent['deposition_status']=='zero_deposit' else 'available_parent_response')
        mean=None if unavailable else total
        if mean is not None:
            W.require(np.isfinite(mean).all(),'The complete correlated-parent analog sum is nonfinite.')
            mean.setflags(write=False)
        identity.update(groups=records,unavailable_components=unavailable,
            mean_V_sha256=None if mean is None else known._array_sha(mean))
        receipt={'kind':KIND,'status':status,'identity':identity,'prior_mass':parent['prior_mass'],
            'log_prior_mass':parent['log_prior_mass'],'prior_count':count,'initial_parent_count':n,
            'zero_input':parent['deposition_status']=='zero_deposit','native_groups':len(records),
            'unavailable_components':unavailable,'source_sha256':_producers(),
            'new_transport':0,'new_native':0,'new_noise':0,'new_scores':0,'scope':SCOPE}
        return receipt,mean


def sample_parent(root,parent_record,times_from_trigger_ns,*,library_binding,trigger_time_ns,
                  parent_onset_absolute_ns,native_response_identity,channels):
    """Single-parent convenience call; bulk callers reuse ParentResponseReader."""
    with ParentResponseReader(root,library_binding,native_response_identity,channels) as reader:
        return reader.sample(parent_record,times_from_trigger_ns,trigger_time_ns=trigger_time_ns,
                             parent_onset_absolute_ns=parent_onset_absolute_ns)


def pre_evidence(response):
    """Extract saved all34 D_scaled; do not perform another quadrature call."""
    contacts=response.get('per_contact')
    base={'status':'unknown_pre_evidence','log_scaled_evidence':None,
        'scale':'D_scaled = D_raw / LSB^(2*34), in the same first-two-pre-mean flat residual coordinates.',
        'scope':'Saved deterministic quadrature evidence; its numerical diagnostics are not Monte Carlo variance or rigorous error bounds.'}
    if not contacts or [row['contact_id'] for row in contacts]!=list(range(1,35)):
        return {**base,'reason':'The complete parent has no saved all34 pre-integral records.'}
    integrals=[row['pre_signal_integral'] for row in contacts]
    if not all(row['status']=='completed' and _finite(row.get('log_probability')) for row in integrals):
        return {**base,'reason':'At least one original pre integral remains unresolved.','contact_integrals':deepcopy(integrals)}
    values=[row['log_probability'] for row in integrals]
    return {**base,'status':'available_saved_pre_evidence','log_scaled_evidence':math.fsum(values),
        'contact_log_integrals':values,'contact_integrals':deepcopy(integrals)}


class ParentHistoryContext:
    """Condition both likelihood and draws on the same complete parent offset."""
    def __init__(self,receipt,mean_V,context_metadata,*,onset_support_ns,
                 quadrature_orders=(12,24,48),quadrature_log_tolerance=1.e-6):
        W.require(receipt.get('kind')==KIND,'Use the authenticated complete-parent response receipt.')
        identity=receipt['identity'];self.receipt=deepcopy(receipt);self.metadata=deepcopy(context_metadata)
        self.channels=deepcopy(identity['channels']);self.trigger_time_ns=identity['trigger_time_ns']
        times=(np.arange(context_metadata['first_sample_index'],context_metadata['stop_sample_index'])*
            context_metadata['sample_period_ns']+context_metadata['adc_phase_ns']-self.trigger_time_ns)
        W.require(times.tolist()==identity['sample_times_from_trigger_ns'] and
            known._array_sha(times)==identity['sample_times_from_trigger_ns_sha256'],
            'Use the original full ADC sample clock; do not align a parent using observation truth.')
        selector_module.ConditionalSelector(context_metadata,self.channels)
        available=receipt['status'] in ('available_parent_response','available_zero_input_response')
        W.require(available or receipt['status']=='unknown_parent_response','Retain explicit parent response availability.')
        W.require((mean_V is not None)==available and (not available or known._array_sha(mean_V)==identity['mean_V_sha256']),
                  'A missing parent response is unknown; a complete mean must retain its exact hash.')
        engine_identity=deepcopy(identity)
        engine_identity['status']='available_known_native_history' if available else 'unknown_native_history'
        fixed=known.KnownNativeHistory(mean_V,engine_identity['status'],engine_identity)
        self._engine=known.KnownHistoryContext(context_metadata['adc_codes'],times,
            trigger_time_ns=self.trigger_time_ns,onset_support_ns=onset_support_ns,known_history=fixed,
            quadrature_orders=quadrature_orders,quadrature_log_tolerance=quadrature_log_tolerance)
        self._zero=np.zeros(self._engine.codes.shape);self._zero.setflags(write=False)
        self.contract=deepcopy(self._engine.contract)
        self.contract.pop('same_declared_background_contract')
        self.contract.update(kind=MEASUREMENT_KIND,parent_response_identity=deepcopy(identity),
            parent_trial_role='Complete correlated parent offset once, including deposits on conditioning frames; extra trial input is identically zero.',
            conditional_integral='Integral L(all original codes | complete parent + residual poles) / integral L(pre codes | same complete parent + residual poles).',
            parent_prior_rule='Apply original positive parent prior before pre evidence. Marginalize as sum(pi D I)/sum(pi D S), never sum(pi I/S).',
            implementation_contract_sha256=W.digest(self._engine.contract),scope=SCOPE)

    def log_likelihood(self):
        response=self._engine.log_likelihood(self._zero)
        response.pop('same_declared_background_contract',None)
        response.update(kind=KIND+'_conditional_probability',conditioning=deepcopy(self.contract),scope=SCOPE)
        if response['status']=='unknown_native_history':response['status']='unknown_parent_response'
        response['pre_evidence']=pre_evidence(response)
        return response

    def draw(self,*,count,seed,batch_size=256):
        result=self._engine.draw(self._zero,count=count,seed=seed,batch_size=batch_size)
        result.pop('same_declared_background_contract',None)
        result.update(kind=KIND+'_conditional_draws',conditioning=deepcopy(self.contract),scope=SCOPE)
        result['pre_means_role']='Residual homogeneous contribution at the first two pre-times; excludes the complete correlated-parent input.'
        if result['status']=='unknown_native_history':result['status']='unknown_parent_response'
        return result


def evaluate_selection(context,context_metadata,channels,anchor_index,*,count,seed,batch_size=256):
    """Explicit fresh draw/selector call; positive-prior zero parents are sampled."""
    W.require(type(anchor_index) is int and type(count) is int and count>0,'Declare an original anchor and positive draw count.')
    selector=selector_module.ConditionalSelector(context_metadata,channels)
    W.require(selector.clock.sample_time_ns(anchor_index)==context.trigger_time_ns,
              'Keep the exact observed absolute trigger anchor.')
    sampled=context.draw(count=count,seed=seed,batch_size=batch_size)
    if sampled['status']!='completed':
        return {'kind':KIND+'_selection_frequency','status':'unknown_parent_response','declared_draws':count,
            'evaluated_draws':0,'selected_count':0,'unknown_count':count,'conditioning':deepcopy(context.contract),
            'scope':SCOPE},None
    codes=selector._checked_codes(sampled['codes'],batched=True)
    decisions=[selection_module.anchor_event(row,anchor_index) for row in selector.evaluate_draws(codes)['rows']]
    selected=sum(value is True for value in decisions);unknown=sum(value is None for value in decisions)
    return {'kind':KIND+'_selection_frequency','status':'completed_with_unknown_selection' if unknown else 'completed',
        'declared_draws':count,'evaluated_draws':count,'selected_count':selected,'unknown_count':unknown,
        'selected_frequency':selected/count,'upper_selected_frequency':(selected+unknown)/count,
        'noise_seed':seed,'anchor_index':anchor_index,'conditioning':deepcopy(context.contract),
        'scope':'Finite new noise frequencies conditional on the same entire parent; K=0 is not proof of zero probability. '+SCOPE},sampled
