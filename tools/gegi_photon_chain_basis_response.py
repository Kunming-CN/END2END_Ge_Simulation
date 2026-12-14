"""Read sealed independent site bases as one real original-atom chain mean.

The native point-charge model explicitly disables diffusion/self-repulsion.
At fixed positions its signed charge is energy-linear. The existing nominal
two-pole analog response is also linear, so filtering the independent bases
and summing E/500-scaled delayed voltages equals filtering their summed signed
currents. This commutation does NOT linearize ADC quantization, saturation,
noise, selection or calibration decisions: the existing conditional ADC engine
receives the complete composed mean once. No physics density is computed here.

Original physical-order vertices and saved atom-specific cumulative L/c remain
in the ledger. First-interaction onset is applied once on the original absolute
ADC clock; source flight is metadata only. A zero-energy vertex needs no basis,
but every positive-energy missing/failed basis makes the whole mean unknown.
No original selected-atom zero class can exclude a complete continuous slot.
"""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import sqlite3

import numpy as np

import gegi_photon_chain_response as chain_response

W = chain_response.W
storage = chain_response.storage
pulse = chain_response.pulse
digital = chain_response.digital
admission = chain_response.admission
KIND = 'gegi_original_atom_photon_chain_site_basis_response_v1'
NUMERICAL_COLUMNS_KIND = 'gegi_independent_site_per_keV_numerical_columns_v1'
BASIS_KIND = 'gegi_photon_chain_site_basis_v1'
HISTORY_KIND = 'gegi_empirical_first_kn_photon_chain_density_v1_history'
TARGET_KIND = 'gegi_original_atom_photon_chain_target_v1'
MEASUREMENT_KIND = chain_response.MEASUREMENT_KIND
FAMILY_FIELDS = ('source_mm', 'incident_keV', 'vertex_count', 'branch', 'interaction_order')
SCOPE = ('One saved original-identity photon-chain history composed from genuine independent '
    '500keV site bases at the exact physical-ordered positions. The complete all34 analog '
    'mean covers original pre/post ADC times, with original atom-specific energies/internal '
    'flight and first onset applied once. No aggregate waveform is decomposed, no new drift '
    'or physical target is computed, and no original selected-atom zero removes a slot. '
    'The energy-linear independent-carrier native model and nominal linear analog response '
    'are explicit assumptions, not experimental validation or linear ADC/noise/selection. '
    'Density, onset/atom/N/order/source priors and source inference remain outside this API.')

_need = chain_response._need
_finite = chain_response._finite
_array_sha = chain_response._array_sha


def _sources():
    return {**chain_response._sources(), 'tools/'+Path(__file__).name: W.sha(__file__)}


class BasisResponseReader(chain_response.ChainResponseReader):
    """Read-only lifetime for one sealed basis store and lazily prepared pulses.

    Metadata bind/read/close are reused from ChainResponseReader; its one-group
    loader/sample are never called. Pulse failures are retained per real basis
    node, so a zero-energy use does not inherit another atom's unused failure.
    """
    def __init__(self, root, complete_binding, native_response_identity, channels):
        super().__init__(root, complete_binding, native_response_identity, channels)
        self._basis_loaded = False; self._basis_error = None
        self._nodes = {}; self._records = {}; self._pulses = {}; self._node_errors = {}
        self._source_observation = None
        self._observations = {}; self._source_hashes = None

    def _read_transient(self, item, current_inputs):
        """Authenticate one atom record/history without retaining it afterward."""
        ref = item['ref']
        if ref in current_inputs:
            _need(current_inputs[ref]['binding'] == item, 'One atom call has conflicting saved-record hashes.')
            return current_inputs[ref]['document']
        shared = ref in self.files
        path = self._bound(item)
        current_inputs[ref] = {'binding': deepcopy(item), 'document': None}
        try:
            document = self.documents[ref] if ref in self.documents else W.read(path)
            current_inputs[ref]['document'] = document
            return document
        finally:
            if not shared:self.files.pop(ref, None)

    def _load_basis(self):
        if self._basis_loaded:return
        complete = self._read(self.complete_binding); self.complete = complete
        _need(complete['kind'] == BASIS_KIND and complete['status'] == 'completed_site_basis_collection',
            'Use the real completed independent site-basis collection, including its saved failures.')
        plan = self._read(complete['plan']); self.plan = plan
        prepared = self._read(complete['preparation_result']); self.prepared = prepared
        _need(plan['kind'] == BASIS_KIND+'_plan' and plan['preparation_result'] == complete['preparation_result'] and
            plan['original_preparation_plan'] == prepared['plan'] and
            complete['target_family'] == plan['target_family'] == prepared['target_family'] and
            complete['slots'] == plan['slots'] and complete['linearity_contract'] == plan['linearity_contract'] and
            complete['original_stratum_denominator'] == plan['original_stratum_denominator'] == prepared['original_stratum_denominator'] and
            complete['native_request'] == plan['native_request'] and
            complete['coordinate_evidence'] == plan['coordinate_evidence'],
            'Bind the genuine complete preparation, all original slots, coordinate proof and basis plan; never selected-positive slots only.')
        source_model = self._read(prepared['model'])
        self._source_observation = source_model['identity']['observation_identity']
        _need(source_model['identity']['native_response_identity'] == self.native_identity and
            source_model['original_trigger_id'] == self._source_observation['original_trigger_id'] == plan['original_trigger_id'],
            'The basis source must retain the actual original ADC/native identity, not a donor or another event with a reused ordinal.')
        self._load_store(BASIS_KIND, prepared['retained_sample_count'])

    def _load_store(self, basis_kind, slot_count):
        """Check the independent charge model and sealed groups after validating the source-specific slots."""
        plan, complete = self.plan, self.complete
        folder = W.safe_path(self.root, self.complete_binding['ref']).parent
        for name, item in complete['artifacts'].items():
            path = self._bound(item)
            _need(path.parent == folder and path.name == name, 'Retain the exact named artifacts in the sealed site-basis directory.')
        request = self._read(complete['native_request']); original = self._read(plan['original_native_request'])
        _need(request == original and complete['native_request']['sha256'] == plan['original_native_request']['sha256'] and
            request['field_cache']['model_sha256'] == request['model_sha256'] and
            request['numerics']['field_policy'] == 'reuse-only' and request['response_mode'] == 'native_signals_only_v1' and
            plan['native_model'] == {'ref': request['model_ref'], 'sha256': request['model_sha256']},
            'Keep the actual independent-carrier model, cached fields and signals-only request.')
        self._bound(plan['native_model']); self._bound(plan['geometry'])
        coordinates = complete['coordinate_evidence']
        _need(coordinates['status'] == 'verified_exact_identity' and coordinates['positions_copied_without_transform'] is True and
            coordinates['geometry'] == plan['geometry'] and coordinates['native_model_sha256'] == request['model_sha256'],
            'Only the saved proved canonical-transport/native coordinate identity is supported.')
        for name in ('authority', 'native_deposit_implementation', 'existing_transport_extractor'):
            self._bound(coordinates[name])
        ready = self._read(complete['native_ready'])
        actual = admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
        _need(actual == self.native_identity == complete['native_response_identity'] == plan['native_response_identity'] and
            ready['channels'] == complete['native_channels'] == self.channels and
            ready['request_sha256'] == complete['native_request']['sha256'] and
            ready['new_field_solve'] is False and complete['new_field_solve'] is False and
            ready['field_cache_sha256'] == actual['field_cache_sha256'] and
            ready['fields']['drift_precision_bits'] == actual['drift_precision_bits'] and
            ready['native_boundary_policy']['analytic_semiconductor_boundary'] == actual['analytic_semiconductor_boundary'] and
            all(ready['source_code_sha256'].get(key) == value for key, value in actual['source_sha256'].items()),
            'Require identical original all34 channels, native arithmetic/model/field and saved readiness.')
        linearity = complete['linearity_contract']
        _need(plan['basis_energy_keV'] == linearity['basis_energy_keV'] == 500. and
            linearity['kind'] == basis_kind+'_independent_charge_energy_linearity' and
            linearity['native_response_identity'] == actual and
            linearity['native_diffusion'] is False and linearity['native_self_repulsion'] is False and
            actual['diffusion'] is False and actual['self_repulsion'] is False and
            linearity['source_to_first_flight_added'] is False and
            linearity['native_deposit_implementation']['sha256'] == request['source_sha256']['simulation/gegi_response.jl'],
            'Scaling is supported only by the declared 500keV independent-charge native-linearity contract.')
        self._bound(linearity['native_deposit_implementation'])
        for module in (pulse, digital):
            ref = 'tools/'+Path(module.__file__).name
            _need(plan['source_sha256'][ref] == W.sha(module.__file__),
                'The saved nominal analog/ADC operator differs from this basis response: '+ref)
        nodes, records = plan['nodes'], complete['basis_records']
        _need(len(nodes) == len(records) and len(plan['slots']) == slot_count,
            'Keep every declared native basis node and every original continuous slot.')
        for index, (node, record) in enumerate(zip(nodes, records, strict=True)):
            group = node['group']; digest = storage.sha(storage.encoded(group))
            _need(node['basis_node_index'] == record['basis_node_index'] == index and
                node['input_sha256'] == record['input_sha256'] == digest and
                record['event_id'] == group['event_id'] == index and record['group_id'] == group['group_id'] == 0 and
                record['basis_energy_keV'] == 500. and record['position_mm'] == node['position_mm'] and
                record['original_indices'] == node['original_indices'] and
                group['site_basis_role'] == basis_kind and group['basis_node_index'] == index and
                group['primary_time_ns'] == group['group_origin_time_ns'] == 0. and
                group['horizon_ns'] == plan['horizon_ns'] and
                group['steps'] == [{'raw_row_index': 0, 'position_mm': node['position_mm'], 'time_ns': 0., 'energy_keV': 500.}],
                'Read actual independent single-deposit 500keV/t0 groups, never an aggregate chain signal.')
            self._nodes[index] = node; self._records[index] = record
        path = self._bound(complete['native_store'])
        _need(path.parent == folder and complete['artifacts'].get(path.name) == complete['native_store'],
            'Bind the exact sealed site-basis event store.')
        store = object.__new__(storage.Store); store.path = path
        store.db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True); self.store = store
        identity = store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
        seal = store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
        expected = {'plan': complete['plan'], 'native_groups': [{'event_id': node['group']['event_id'],
            'group_id': 0, 'input_sha256': node['input_sha256']} for node in nodes]}
        _need(identity is not None and seal is not None and
            json.loads(identity[0]) == {'kind': storage.KIND, 'identity': {
                'plan_sha256': complete['plan']['sha256'], 'request_sha256': complete['native_request']['sha256']}} and
            json.loads(seal[0]) == complete['store_seal'] == expected and
            list(store.keys()) == [(node['group']['event_id'], 0) for node in nodes],
            'The original basis store identity/seal must retain every declared success and failure.')
        self._basis_loaded = True

    def _site_pulse(self, node_index, sample_index, site_index, position):
        _need(type(node_index) is int and node_index in self._nodes, 'A positive-energy vertex has no declared native basis.')
        node = self._nodes[node_index]; record = self._records[node_index]
        _need(node['position_mm'] == position and {'sample_index': sample_index, 'site_index': site_index} in node['original_indices'],
            'Reuse only the exact physical-order site mapping and identical native position.')
        if node_index in self._node_errors:
            raise chain_response.ChainResponseUnavailable(self._node_errors[node_index])
        if node_index not in self._pulses:
            try:
                _need(record['native_qualified'] is True and record['terminal_contacts_complete'] is True and
                    record['status'] == 'available_site_basis' and
                    self.store.has(record['event_id'], record['group_id'], record['input_sha256']),
                    'This positive-energy vertex has a saved missing/failed basis; do not substitute zero.')
                event, signals = self.store.read(record['event_id'], record['group_id'], with_signals=True)
                _need(event['input_group'] == node['group'] and event['input_event_sha256'] == record['input_sha256'] and
                    event['event_id'] == record['event_id'] and event['status'] == record['native_status'] and
                    digital.terminal_contacts_complete(event) and signals is not None,
                    'Keep the exact qualified original basis group, terminal contacts and all34 signed waveforms.')
                self._pulses[node_index] = pulse.prepare_native(signals, self.channels, terminal_complete=True)
            except (ValueError, W.ControlError) as error:
                self._node_errors[node_index] = str(error); raise
        return self._pulses[node_index], record

    def numerical_site_columns(self, sample_index, times_ns, *, trigger_time_ns):
        """Return distinct numerical-guide metadata and real volts/keV columns.

        No physical history with invented energies/atoms is constructed. The
        original saved record supplies ONLY positions/onset/geometry-clock
        evidence; its selected atom, density and outcome never select a site.
        """
        import gegi_physical_history_native as bridge
        columns=None;slot=source=None;sites=[];clock=None;reason=None
        times=np.asarray(times_ns,dtype=float)
        try:
            if self._basis_error is not None:raise chain_response.ChainResponseUnavailable(self._basis_error)
            try:self._load_basis()
            except (OSError,ValueError,KeyError,TypeError,sqlite3.Error,W.ControlError) as error:
                self._basis_error=str(error);raise
            _need(type(sample_index) is int and 0<=sample_index<len(self.plan['slots']),
                  'Use an original continuous slot, never a selected-positive subset.')
            slot=self.plan['slots'][sample_index];source=self._read(slot['source_record'])
            model=self._read(self.prepared['model']);contract=model['compatibility_contract']
            _need(not slot['all_atom_zero_proved'] and source['sample_index']==sample_index and
                  source['proposal_draw']['free_vector']==slot['original_free_vector'] and
                  source['clock_contract']==slot['clock_contract'] and
                  _finite(trigger_time_ns) and trigger_time_ns==slot['clock_contract']['trigger_time_ns'] and
                  times.ndim==1 and len(times)>0 and np.isfinite(times).all() and np.all(np.diff(times)>0.) and
                  [34,len(times)]==contract['full_shape'] and _array_sha(times)==contract['sample_times_ns_sha256'],
                  'Keep the original all34 sample clock, continuous positions and first onset; all-atom-zero/unknown input is not a zero column.')
            clock=source['evaluation']['clock'];points=[site['position_mm'] for site in slot['sites']]
            lengths=[math.dist(a,b) for a,b in zip(points,points[1:])];offsets=[0.];distance=0.
            for length in lengths:
                distance=math.fsum((distance,length));offsets.append(distance/bridge.C_MM_PER_NS)
            _need(clock['clock']=='first_interaction_relative_ns' and clock['leg_lengths_mm']==lengths and
                  clock['interaction_offsets_ns']==offsets and clock['speed_of_light_mm_per_ns']==bridge.C_MM_PER_NS and
                  all(_finite(value) and value>=0. for value in offsets) and
                  _finite(slot['first_interaction_onset_relative_ns']),
                  'Use the complete original cumulative intervertex L/c clock; do not add source-to-first flight.')
            first=trigger_time_ns+slot['first_interaction_onset_relative_ns'];absolute=times+trigger_time_ns
            _need(_finite(first) and np.isfinite(absolute).all(),'The original absolute ADC/first-onset clock is unavailable.')
            values=np.zeros((34,len(times),len(points)))
            for index,site in enumerate(slot['sites']):
                prepared,record=self._site_pulse(site['basis_node_index'],sample_index,index,site['position_mm'])
                onset=first+offsets[index];_need(_finite(onset),'The original site onset is not representable.')
                elapsed=absolute-onset;active=elapsed>=0.
                values[:,active,index]=pulse._sample_pulse(prepared,elapsed[active])/500.
                sites.append({'physical_order_index':index,'original_site_slot':site['original_site_slot'],
                    'position_mm':deepcopy(site['position_mm']),'basis_node_index':site['basis_node_index'],
                    'event_id':record['event_id'],'group_id':record['group_id'],'input_sha256':record['input_sha256'],
                    'basis_energy_keV':500.,'interaction_offset_ns':offsets[index],
                    'onset_absolute_ns':onset,'sampled_after_onset_count':int(np.sum(active))})
            _need(np.isfinite(values).all(),'A genuine site basis column is numerically unavailable, not zero.')
            values.setflags(write=False);columns=values
        except (OSError,ValueError,KeyError,TypeError,IndexError,sqlite3.Error,W.ControlError,OverflowError) as error:
            columns=None;reason=str(error)
        identity={'kind':NUMERICAL_COLUMNS_KIND,'site_basis_completion':deepcopy(self.complete_binding),
            'site_basis_plan':None if self.complete is None else deepcopy(self.complete['plan']),
            'source_preparation':None if self.complete is None else deepcopy(self.complete['preparation_result']),
            'source_continuous_record':None if slot is None else deepcopy(slot['source_record']),
            'sample_index':sample_index,'full_shape':[34,len(times)],'column_order':'physical interaction order',
            'position_time_point':None if slot is None or slot['original_free_vector'] is None else
                [*slot['original_free_vector'][:3*len(slot['sites'])],slot['first_interaction_onset_relative_ns']],
            'trigger_time_ns':trigger_time_ns,'sample_times_from_trigger_ns_sha256':_array_sha(times),
            'source_clock_evidence':deepcopy(clock),'site_components':sites,
            'native_response_identity':deepcopy(self.native_identity),'channels':deepcopy(self.channels),
            'coordinate_evidence':None if self.complete is None else deepcopy(self.complete['coordinate_evidence']),
            'linearity_contract':None if self.complete is None else deepcopy(self.complete['linearity_contract']),
            'raw_columns_volts_per_keV_sha256':None if columns is None else _array_sha(columns),
            'source_to_first_flight_added':False,'physical_history_constructed':False,
            'original_selected_atom_or_energy_used_to_choose_columns':False,
            'scope':'Numerical proposal columns from real independent 500keV site signals; not a physical chain event, target, ADC likelihood or chain completion.'}
        return {'kind':NUMERICAL_COLUMNS_KIND,'status':'available_numerical_site_columns' if columns is not None else
            'unknown_numerical_site_columns','identity':identity,'reason':reason,'input_bindings':list(self.files.values()),
            'source_sha256':{**_sources(),'tools/gegi_physical_history_native.py':W.sha(bridge.__file__)},
            'new_native':0,'new_target_evaluations':0,'new_scores':0,'new_noise':0},columns

    def _native_joint_source(self, record, slot, current_inputs):
        """Authenticate new atom/E2 draws while retaining the original xyz/time."""
        kind='gegi_native_energy_joint_photon_chain_preparation_v1'
        plan=self._read(record['plan']);packet=self._read(record['proposal_samples']);sample=record['proposal_draw']
        _need(plan['kind']==kind+'_plan' and plan['source_preparation']==self.complete['preparation_result'] and
              plan['site_basis_complete']==self.complete_binding and
              plan['original_position_time_seed']==record['original_position_time_seed']==slot['seed'] and
              plan['joint_energy_seed']==record['joint_energy_seed']==record['seed']==sample['seed'] and
              record['source_continuous_record']==slot['source_record'] and record['roster_binding']==slot['roster_binding'] and
              record['position_time_source_packet']==self.prepared['continuous_proposal_samples'] and
              packet['kind']==kind+'_samples' and packet['plan']==record['plan'] and
              packet['samples'][record['sample_index']]==sample and sample['sample_id']==record['sample_id'],
              'Bind the true new joint-energy preparation/draw and the exact original saved position-time source; never relabel an old selected sample.')
        new=sample['free_vector'];old=slot['original_free_vector']
        _need(type(new) is list and type(old) is list and len(new)==len(old)==8 and
              all(_finite(value) for value in new) and
              [new[i] for i in (0,1,2,3,4,5,7)]==[old[i] for i in (0,1,2,3,4,5,7)],
              'Only the new atom and terminal energy may differ; original physical-order positions/first onset remain exact.')
        saved=self._read_transient(record['joint_draw'],current_inputs)
        model=self._read_transient(record['guide_binding'],current_inputs);draw=saved['draw']
        _need(saved['kind']==kind+'_saved_joint_draw' and saved['plan']==record['plan'] and
              saved['guide']==record['guide_binding'] and draw['status']=='sampled_normalized_joint_atom_energy' and
              draw['model_sha256']==W.digest(model) and draw['seed']==record['seed'] and
              draw['sample_index']==record['sample_index'] and draw['free_vector']==new and
              draw['selected_atom_index']==record['selected_atom_index'] and
              draw['selected_atom_identity']==record['selected_atom_identity'] and
              draw['original_physical_atom_mass']==record['selected_physical_atom_mass'] and
              draw['logq_joint_atom_energy']==record['logq_atom_energy'] and
              draw['last_deposit_keV']==new[6] and draw['raw_draw']['uniforms']==record['joint_uniforms'] and
              record['history']['ledger']['vertices'][-1]['deposited_energy_keV']==new[6],
              'The new energy/original atom must come from the actually saved joint draw and its true canonical energy ledger.')
        return True

    def sample(self, sample_index, target_record_binding, full_context_prepared_binding,
               context_metadata, *, history_binding=None):
        """Return (new basis receipt, complete original34xT volts or None).

        target_record_binding names a genuine saved original-identity target
        record with its evaluation/history/ledger, not the old selected atom's
        classification. An optional separately saved history must equal that
        inline history exactly. full_context_prepared_binding names the real
        original ADC context; supplied metadata must match its codes/clock.
        No selector, target, worker, ADC likelihood or noise API is invoked.
        Current atom record/history documents are transient. Only genuine
        shared basis/context inputs and pulses remain cached across calls;
        each receipt binds those shared inputs and this atom's own documents.
        """
        W.require(type(sample_index) is int and sample_index >= 0, 'Use the original nonnegative continuous sample index.')
        mean = None; unavailable = []; record = history = slot = None
        current_inputs = {}
        times = np.array([], dtype=float); trigger = onset = None; sites = []; zero_sites = []
        try:
            if self._basis_error is not None:
                raise chain_response.ChainResponseUnavailable(self._basis_error)
            try:self._load_basis()
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, W.ControlError) as error:
                self._basis_error = str(error); raise
            _need(sample_index < len(self.plan['slots']), 'The original continuous slot is absent; never renumber an available subset.')
            slot = self.plan['slots'][sample_index]
            _need(slot['sample_index'] == sample_index and slot['all_atom_zero_proved'] is False,
                'A proved all-atom zero slot requires no response; do not fabricate an independent positive-source zero waveform.')
            record = self._read_transient(target_record_binding, current_inputs); history = record['history']
            if history_binding is not None:
                _need(self._read_transient(history_binding, current_inputs) == history, 'Keep the exact separately bound saved target history.')
            if record['kind']=='gegi_native_energy_joint_photon_chain_preparation_v1_sample':
                same_source=self._native_joint_source(record,slot,current_inputs)
            else:same_source=(record['seed']==slot['seed'] and record['proposal_draw']['free_vector']==slot['original_free_vector'])
            _need(record['sample_index'] == sample_index and same_source and
                record['original_trigger_id'] == self.plan['original_trigger_id'] and
                record['clock_contract'] == slot['clock_contract'] and
                all(record['stratum'][key] == self.plan['target_family'][key] for key in FAMILY_FIELDS) and
                record['geometry'] == self.plan['geometry'] and record['native_model'] == self.plan['native_model'] and
                record['native_request']['sha256'] == self.plan['original_native_request']['sha256'],
                'The actual atom history must retain this complete continuous slot/source/line/order/native/geometry/clock identity.')
            self._bound(record['native_request']); self._bound(record['geometry'])
            original_atom = record.get('selected_atom_identity', record['stratum'].get('atom_identity'))
            _need(history is not None and history['kind'] == HISTORY_KIND and history['target_wrapper_kind'] == TARGET_KIND and
                history['history_id'] == record['sample_id'] and history['source_id'] == record['source_id'] and
                history['coordinate_frame'] == 'canonical_transport_world_mm' and
                all(history[key] == self.plan['target_family'][key] for key in ('source_mm', 'incident_keV', 'vertex_count', 'branch')) and
                history['original_atom_identity'] == record['evaluation']['original_atom_identity'] == original_atom and
                record['evaluation']['target_wrapper_kind'] == TARGET_KIND and
                history['atom_identity_validation']['status'] == 'validated_original_atom_identity' and
                history['ledger'] == record['evaluation'][history['branch']+'_ledger'] and
                history['clock'] == record['evaluation']['clock'] and
                history['physical_branch_density'] == record['physical_branch_density'] == record['evaluation'][history['branch']] and
                history['target_flags'] == record['target_flags'] == record['evaluation']['target_flags'][history['branch']],
                'Use a genuinely saved identity-aware target evaluation and its unchanged physical energy/clock ledger.')
            ledger = history['ledger']; offsets = history['clock']['interaction_offsets_ns']
            _need(ledger is not None and len(ledger['vertices']) == len(slot['sites']) == history['vertex_count'] == len(offsets) and
                history['clock']['clock'] == 'first_interaction_relative_ns' and offsets[0] == 0. and
                all(_finite(value) and value >= 0. for value in offsets) and
                all(a <= b for a, b in zip(offsets, offsets[1:])),
                'Retain the complete finite ordered energy ledger and its already accumulated internal photon-flight clock.')
            context = self._read(full_context_prepared_binding)
            source_plan = self._read(self.prepared['plan']); declared_context = source_plan['configuration'].get('selection_design', {}).get('full_context_prepared')
            _need(declared_context is None or declared_context == full_context_prepared_binding,
                'Use the same explicitly bound original ADC context as the source preparation.')
            _need(context['kind'] == 'gegi_full_context_latent_integral_v1' and
                context['original_trigger_id'] == record['original_trigger_id'] and
                context['original_archive'] == self._source_observation['archive'] and
                context['native_response_identity'] == self.native_identity,
                'Bind the original complete ADC context and unchanged native identity, not a cropped or rescaled observation.')
            context_path = W.safe_path(self.root, full_context_prepared_binding['ref'])
            observed = {'ref': (context_path.parent/'observed-context.npz').relative_to(self.root).as_posix(),
                'sha256': context['artifacts']['observed-context.npz']}
            observed_path = self._bound(observed)
            if observed['ref'] not in self._observations:
                with np.load(observed_path, allow_pickle=False) as arrays:
                    codes, times = arrays['codes'].copy(), arrays['times_ns'].copy()
                codes.setflags(write=False); times.setflags(write=False)
                self._observations[observed['ref']] = codes, times
            codes, times = self._observations[observed['ref']]
            trigger = slot['clock_contract']['trigger_time_ns']; onset = record['first_interaction_onset_absolute_ns']
            relative_onset = record['onset_relative_ns']
            expected_times = (np.arange(context_metadata['first_sample_index'], context_metadata['stop_sample_index'])*
                context_metadata['sample_period_ns']+context_metadata['adc_phase_ns']-trigger)
            _need(_finite(trigger) and _finite(onset) and _finite(relative_onset) and
                relative_onset == slot['first_interaction_onset_relative_ns'] and onset == trigger+relative_onset and
                times.ndim == 1 and len(times) >= 3 and np.isfinite(times).all() and np.all(np.diff(times) > 0.) and
                times.tolist() == context['sample_time_from_trigger_ns'] == slot['clock_contract']['sample_times_ns'] and
                np.array_equal(times, expected_times) and np.array_equal(codes, np.asarray(context_metadata['adc_codes'])) and
                list(codes.shape) == context['measurement_contract']['full_shape'] == [34, len(times)],
                'Keep every original ADC code/pre/post sample and add original trigger plus first onset exactly once.')
            absolute = times+trigger; _need(np.isfinite(absolute).all(), 'The complete original absolute sample clock must be finite.')
            mean = np.zeros((34, len(times))); positive = 0
            expected_steps = []
            for index, (vertex, site) in enumerate(zip(ledger['vertices'], slot['sites'], strict=True)):
                energy = vertex['deposited_energy_keV']; offset = vertex['time_from_first_interaction_ns']
                _need(vertex['vertex_index'] == site['site_index'] == site['physical_order_index'] == index and
                    site['original_site_slot'] == self.plan['target_family']['interaction_order'][index] and
                    vertex['position_mm'] == site['position_mm'] and offset == offsets[index] and
                    _finite(energy) and energy >= 0.,
                    'Use all original physical-order positions, nonnegative real atom energies and saved internal L/c offsets without clipping.')
                if energy == 0.:
                    zero_sites.append(index); sites.append({'site_index': index, 'original_site_slot': site['original_site_slot'],
                        'position_mm': deepcopy(site['position_mm']), 'energy_keV': energy, 'internal_offset_ns': offset,
                        'status': 'zero_energy_vertex_no_basis_required', 'basis_node_index': site['basis_node_index']})
                    continue
                positive += 1
                expected_steps.append({'raw_row_index': index, 'position_mm': vertex['position_mm'], 'time_ns': offset, 'energy_keV': energy})
                component = {'site_index': index, 'original_site_slot': site['original_site_slot'],
                    'position_mm': deepcopy(site['position_mm']), 'energy_keV': energy, 'basis_energy_keV': 500.,
                    'energy_scale': energy/500., 'internal_offset_ns': offset,
                    'basis_node_index': site['basis_node_index'], 'status': 'unknown_positive_energy_site_basis'}
                if site['basis_node_index'] in self._records:
                    saved = self._records[site['basis_node_index']]
                    component.update(**{key: deepcopy(saved[key]) for key in
                        ('event_id', 'group_id', 'input_sha256', 'native_status', 'native_qualified', 'terminal_contacts_complete')})
                sites.append(component)
                prepared, basis_record = self._site_pulse(site['basis_node_index'], sample_index, index, site['position_mm'])
                site_onset = onset+offset
                _need(_finite(site_onset), 'The actual atom site onset is not representable; never truncate late vertices.')
                active = absolute >= site_onset
                mean[:, active] += energy/500.*pulse._sample_pulse(prepared, absolute[active]-site_onset)
                component.update(onset_absolute_ns=site_onset, terminal_contacts_complete=True,
                    native_last_knot_ns=float(prepared.time_ns[-1]), status='composed_real_site_basis')
            _need(positive > 0 and history['native_requestable'] is True and
                history['native_steps_transport_world_mm'] == expected_steps and
                history['zero_deposit_vertex_indices'] == zero_sites and np.isfinite(mean).all(),
                'Require a genuine positive-deposit history and complete finite composed mean; zero/failed histories are not fabricated waveforms.')
            mean.setflags(write=False)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, W.ControlError) as error:
            mean = None; unavailable.append({'status': 'unknown_atom_site_basis_response', 'reason': str(error)})
        chain = None if history is None else {key: deepcopy(history.get(key)) for key in
            ('history_id', 'source_id', 'branch', 'vertex_count', 'incident_keV', 'source_mm', 'status',
             'coordinate_frame', 'clock', 'original_atom_identity', 'atom_identity_validation', 'current_atom_resolution')}
        identity = {'kind': KIND, 'source_provenance_kind': 'independent_site_basis_composition',
            'site_basis_completion': deepcopy(self.complete_binding),
            'site_basis_plan': None if self.complete is None else deepcopy(self.complete['plan']),
            'source_preparation': None if self.complete is None else deepcopy(self.complete['preparation_result']),
            'source_continuous_record': None if slot is None else deepcopy(slot['source_record']),
            'source_roster': None if slot is None else deepcopy(slot['roster_binding']),
            'sample_index': sample_index, 'original_trigger_id': None if self.plan is None else self.plan['original_trigger_id'],
            'source_record': deepcopy(target_record_binding), 'history_binding': deepcopy(history_binding),
            'history_inline_sha256': None if history is None else W.digest(history),
            'full_context_prepared': deepcopy(full_context_prepared_binding), 'chain': chain,
            'trigger_time_ns': trigger, 'first_interaction_onset_absolute_ns': onset,
            'sample_times_from_trigger_ns': times.tolist(), 'sample_times_from_trigger_ns_sha256': _array_sha(times),
            'absolute_sample_times_ns_sha256': None if trigger is None else _array_sha(times+trigger),
            'full_shape': [34, len(times)], 'native_response_identity': deepcopy(self.native_identity),
            'channels': deepcopy(self.channels), 'site_components': sites, 'zero_deposit_vertex_indices': zero_sites,
            'native_store': None if self.complete is None else deepcopy(self.complete['native_store']),
            'native_request': None if self.complete is None else deepcopy(self.complete['native_request']),
            'native_ready': None if self.complete is None else deepcopy(self.complete['native_ready']),
            'coordinate_evidence': None if self.complete is None else deepcopy(self.complete['coordinate_evidence']),
            'linearity_contract': None if self.complete is None else deepcopy(self.complete['linearity_contract']),
            'unavailable_components': unavailable, 'mean_V_sha256': None if mean is None else _array_sha(mean),
            'role': 'one_declared_ordered_single_photon_chain', 'clock': 'acquisition_absolute_ns',
            'onset_rule': 'Original trigger plus first relative onset once; add each saved internal L/c offset once. Source-to-first flight is not added.',
            'analog_rule': 'Only the saved nominal linear two-pole analog operator commutes with the site sum. ADC/noise/saturation/selection act on the complete mean afterward.'}
        inputs = {**self.files, **{ref: value['binding'] for ref, value in current_inputs.items()}}
        if self._source_hashes is None:self._source_hashes = _sources()
        return {'kind': KIND, 'status': 'available_chain_response' if mean is not None else 'unknown_chain_response',
            'identity': identity, 'physical_status': None if history is None else history['status'],
            'unavailable_components': unavailable, 'input_bindings': deepcopy(list(inputs.values())),
            'source_sha256': deepcopy(self._source_hashes),
            'new_field_solve': False, 'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0,
            'scope': SCOPE}, mean


class BasisChainHistoryContext:
    """Use the existing known-mean ADC engine with an identically zero trial."""
    response_kind = KIND
    scope = SCOPE
    input_role = 'One original-atom chain composed from sealed independent site bases, including pre frames; extra trial is identically zero.'
    residual_role = 'Residual homogeneous contribution only; excludes the complete atom-specific chain input.'
    def __init__(self, receipt, mean_V, context_metadata, *, onset_support_ns,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1.e-6):
        import gegi_known_history_context as known
        import gegi_conditional_adc_selector as selector
        W.require(receipt.get('kind') == self.response_kind, 'Use the genuine independent-site-basis response receipt.')
        identity = receipt['identity']; self.receipt = deepcopy(receipt); self.metadata = deepcopy(context_metadata)
        self.channels = deepcopy(identity['channels']); self.trigger_time_ns = identity['trigger_time_ns']
        W.require(_finite(self.trigger_time_ns), 'The real original trigger clock must be available before constructing an ADC context.')
        times = (np.arange(context_metadata['first_sample_index'], context_metadata['stop_sample_index'])*
            context_metadata['sample_period_ns']+context_metadata['adc_phase_ns']-self.trigger_time_ns)
        W.require(times.tolist() == identity['sample_times_from_trigger_ns'] and
            _array_sha(times) == identity['sample_times_from_trigger_ns_sha256'],
            'Keep the original complete ADC sample clock and all known-chain pre-frame means.')
        selector.ConditionalSelector(context_metadata, self.channels)
        available = receipt['status'] == 'available_chain_response'
        W.require(available or receipt['status'] == 'unknown_chain_response', 'Keep explicit independent-basis response availability.')
        W.require((mean_V is not None) == available and
            (not available or _array_sha(mean_V) == identity['mean_V_sha256']), 'Bind the complete composed mean; missing basis input stays unknown.')
        engine_identity = deepcopy(identity)
        engine_identity['status'] = 'available_known_native_history' if available else 'unknown_native_history'
        fixed = known.KnownNativeHistory(mean_V, engine_identity['status'], engine_identity)
        self._engine = known.KnownHistoryContext(context_metadata['adc_codes'], times,
            trigger_time_ns=self.trigger_time_ns, onset_support_ns=onset_support_ns, known_history=fixed,
            quadrature_orders=quadrature_orders, quadrature_log_tolerance=quadrature_log_tolerance)
        self._zero = np.zeros(self._engine.codes.shape); self._zero.setflags(write=False)
        self.contract = deepcopy(self._engine.contract); self.contract.pop('same_declared_background_contract')
        self.contract.update(kind=MEASUREMENT_KIND, chain_response_identity=deepcopy(identity),
            chain_input_role=self.input_role,
            conditional_integral='Integral L(all original codes | same complete chain + residual poles) / integral L(pre codes | same complete chain + residual poles).',
            residual_state_measure='The existing flat two-pole residual measure in first-two-pre-time coordinates; no chain input is added to those coefficients twice.',
            partition_rule='onset_support_ns is the original pre/post partition, not an onset prior.',
            prior_rule='No physical density, atom/onset/N/order/source prior or population/library weight is inserted.',
            implementation_contract_sha256=W.digest(self._engine.contract), scope=self.scope)

    def log_likelihood(self):
        result = self._engine.log_likelihood(self._zero); result.pop('same_declared_background_contract', None)
        result.update(kind=self.response_kind+'_conditional_probability', conditioning=deepcopy(self.contract), scope=self.scope)
        if result['status'] == 'unknown_native_history':result['status'] = 'unknown_chain_response'
        result['pre_evidence'] = chain_response.pre_evidence(result)
        return result

    def draw(self, *, count, seed, batch_size=256):
        result = self._engine.draw(self._zero, count=count, seed=seed, batch_size=batch_size)
        result.pop('same_declared_background_contract', None)
        result.update(kind=self.response_kind+'_conditional_draws', conditioning=deepcopy(self.contract), scope=self.scope)
        result['pre_means_role'] = self.residual_role
        if result['status'] == 'unknown_native_history':result['status'] = 'unknown_chain_response'
        return result
