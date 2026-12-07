"""Real saved native columns and original ADC for a numerical energy guide.

The output is y=P2(codes*LSB)/sigma and A=P2(site_volts_per_keV)/sigma,
using the existing chain fitter's full34 projected-Gaussian metric. No physical
history with invented 500/0 energies, density, exact ADC factor or probability
model is constructed. Only explicit for_slot calls form these numerical arrays.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import gegi_photon_chain_adc as adc
import gegi_photon_chain_basis_response as basis_response
import gegi_photon_chain_fit as fit

W=basis_response.W
KIND='gegi_saved_native_two_site_energy_guide_input_v1'
PREPARATION_KIND='gegi_complete_atom_photon_chain_proposal_preparation_v1'
SCOPE=('Numerical joint(atom,E_last) proposal inputs at one saved physical-ordered two-site '
    'position/first-onset point. The complete original atom roster is unchanged. Real independent '
    '500keV site signals supply volts/keV columns; all original34 ADC channels and pre/post '
    'samples enter the existing two-pole projected Gaussian residual metric. This approximation '
    'is neither the exact ADC likelihood nor a physical energy/source prior. No old selected '
    'atom outcome, old terminal-energy coordinate, q_atom, ADC score, guide model or draw is reused.')


class NativeEnergyInputs:
    """One read-only basis lifetime; common y and per-slot A are reusable.

    for_slot(index) returns {status,y,A,identity,roster,roster_binding,...}.
    y has shape(34*T,), A has shape(34*T,2), and both are read-only Float64.
    An unavailable basis/roster yields unknown with arrays=None, never zeros.
    The caller explicitly builds/saves its guide; this provider does neither.
    """
    def __init__(self,root,*,preparation_result,site_basis_complete,full_context_prepared,
                 original_trigger_id,onset_support_ns):
        self.root=Path(root).resolve();W.require(self.root==W.ROOT,'Use the existing project and its real saved inputs.')
        self.files={};self.documents={};self._inputs={};self._y=None
        self.preparation_binding=deepcopy(preparation_result);self.basis_binding=deepcopy(site_basis_complete)
        self.context_binding=deepcopy(full_context_prepared)
        self.prepared=self._read(preparation_result);self.complete=self._read(site_basis_complete)
        W.require(self.prepared['kind']==PREPARATION_KIND and self.prepared['original_trigger_id']==original_trigger_id and
                  self.complete['kind']==basis_response.BASIS_KIND and self.complete['preparation_result']==preparation_result and
                  self.complete['target_family']==self.prepared['target_family'] and
                  self.complete['original_stratum_denominator']==self.prepared['original_stratum_denominator'],
                  'Bind the same genuine complete-atom preparation, all original indices and independent site bases.')
        declaration={'full_context_prepared':full_context_prepared,'original_trigger_id':original_trigger_id,
                     'onset_support_ns':deepcopy(onset_support_ns)}
        self.observation,self.metadata,self.codes,self.times=adc._observation(self.root,declaration,self.files)
        self.codes.setflags(write=False);self.times.setflags(write=False)
        self.reader=basis_response.BasisResponseReader(self.root,site_basis_complete,
            self.observation['native_response_identity'],self.observation['native_channels'])
        self.model=self._read(self.prepared['model']);self.contract=self.model.get('compatibility_contract')
        self.sigma_V=fit.SIGMA_V

    def _bound(self,item):
        path=W.safe_path(self.root,item['ref'])
        if item['ref'] not in self.files:
            W.require(path.is_file() and W.sha(path)==item['sha256'],'A saved native-energy input changed: '+item['ref'])
            self.files[item['ref']]=deepcopy(item)
        else:W.require(self.files[item['ref']]==item,'Conflicting native-energy input hashes.')
        return path

    def _read(self,item):
        path=self._bound(item)
        if item['ref'] not in self.documents:self.documents[item['ref']]=W.read(path)
        return self.documents[item['ref']]

    def __enter__(self):return self

    def __exit__(self,*args):self.close()

    def close(self):self.reader.close()

    def for_slot(self,index):
        from gegi_full_context_proposal import project_two
        import gegi_full_context_proposal as projection
        W.require(type(index) is int and 0<=index<self.prepared['original_stratum_denominator'],
                  'Use the unchanged original continuous index, including zero/unknown slots.')
        if index in self._inputs:return self._inputs[index]
        roster=roster_binding=record_binding=point=columns_receipt=None;y=A=None;reason=None
        family=self.prepared['target_family']
        try:
            W.require(self.prepared['status']=='prepared_complete_atom_samples' and family['vertex_count']==2 and
                      family['branch']=='escape' and self.contract is not None,
                      'This explicitly supported numerical input uses one complete-roster two-site escape family, without changing N/branch.')
            contract=self.contract;observed=self.observation
            W.require(contract['original_trigger_id']==observed['original_trigger_id'] and
                      contract['archive']==observed['archive'] and
                      contract['archive_adc_sha256']==observed['original_archive_adc_sha256'] and
                      contract['archive_record_sha256']==observed['original_archive_record_sha256'] and
                      contract['full_shape']==observed['full_shape'] and
                      contract['sample_times_ns_sha256']==observed['sample_times_from_trigger_ns_sha256'] and
                      contract['native_response_identity']==observed['native_response_identity'],
                      'Use the exact original full34 ADC/record/sample clock and native identity from this source preparation.')
            spec=self.prepared['records'][index];record_binding=deepcopy(spec['record'])
            source=self._read(record_binding);roster_binding=deepcopy(spec['atom_proposal'])
            wrapper=self._read(roster_binding);roster=wrapper['result'];free=source['proposal_draw']['free_vector']
            W.require(spec['sample_index']==source['sample_index']==index and source['plan']==self.prepared['plan'] and
                      source['proposal_samples']==self.prepared['proposal_samples'] and source['target_family']==family and
                      source['atom_proposal_binding']==roster_binding and wrapper['bindings']['sample_index']==index and
                      wrapper['bindings']['plan']==self.prepared['plan'] and roster['atom_policy']=='complete_atoms' and
                      type(free) is list and len(free)==8 and all(type(value) in (int,float) and math.isfinite(value) for value in free),
                      'Retain this exact original position/onset point and full roster; no selected atom or old terminal-energy outcome is substituted.')
            point=[*free[:6],free[-1]]
            W.require(roster['roster_complete'] is True and type(roster['full_roster']) is list and roster['full_roster'] and
                      [row['atom_index'] for row in roster['full_roster']]==list(range(len(roster['full_roster']))),
                      'Missing complete physical support stays unknown; no subset or fabricated atom is used for energy guidance.')
            volts=np.asarray(self.codes,dtype=float)*adc.response.digital._LSB_V
            W.require(basis_response._array_sha(volts)==contract['observed_volts_sha256'],
                      'Use the fixed original ADC scale; do not subtract selector baseline or change per-event gain.')
            columns_receipt,raw=self.reader.numerical_site_columns(index,self.times,trigger_time_ns=observed['trigger_time_ns'])
            W.require(raw is not None and columns_receipt['status']=='available_numerical_site_columns' and
                      raw.shape==(*self.codes.shape,2) and columns_receipt['identity']['position_time_point']==point,
                      'Both real per-keV site columns must be available at this exact physical order and original clock.')
            if self._y is None:
                self._y=(project_two(volts,self.times)/self.sigma_V).ravel(order='C');self._y.setflags(write=False)
            y=self._y;A=(project_two(raw,self.times)/self.sigma_V).reshape(self.codes.size,2)
            W.require(np.isfinite(y).all() and np.isfinite(A).all(),'The original projected numerical metric is unavailable, not a zero response.')
            A.setflags(write=False)
        except (OSError,ValueError,KeyError,IndexError,TypeError,W.ControlError,np.linalg.LinAlgError) as error:
            y=A=None;reason=str(error)
        identity={'kind':KIND,'sample_index':index,'original_trigger_id':self.prepared['original_trigger_id'],
            'source_preparation':deepcopy(self.preparation_binding),'site_basis_completion':deepcopy(self.basis_binding),
            'full_context_prepared':deepcopy(self.context_binding),'source_continuous_record':record_binding,
            'source_roster':roster_binding,'target_family':{key:deepcopy(family[key]) for key in
                ('source_mm','incident_keV','vertex_count','branch','interaction_order')},
            'atom_measure':self.prepared['atom_measure'],'position_time_point':point,
            'position_time_parameter_order':['vertex_0_x_mm','vertex_0_y_mm','vertex_0_z_mm',
                'vertex_1_x_mm','vertex_1_y_mm','vertex_1_z_mm','first_interaction_onset_ns'],
            'original_stratum_denominator':self.prepared['original_stratum_denominator'],
            'observation_identity':deepcopy(self.observation),'observed_shape':list(self.codes.shape),
            'native_response_identity':deepcopy(self.observation['native_response_identity']),
            'channels':deepcopy(self.observation['native_channels']),
            'numerical_columns':columns_receipt,
            'whitening':{'kind':'existing_full34_two_pole_projected_gaussian_metric',
                'projection':{'ref':'tools/gegi_full_context_proposal.py','sha256':W.sha(projection.__file__),'function':'project_two'},
                'scale_source':{'ref':'tools/gegi_photon_chain_fit.py','sha256':W.sha(fit.__file__),'constant':'SIGMA_V'},
                'sigma_V':self.sigma_V,'sigma_rule':'sqrt(optional_noise_rms_V^2 + fixed_ADC_LSB_V^2/12)',
                'pole_taus_ns':[float(value) for value in projection.metric.window.POLE_TAUS_NS],
                'y_rule':'P2(original_codes * fixed_LSB_V) / sigma_V, flattened C order',
                'A_rule':'P2(real independent site volts_per_keV) / sigma_V; columns follow physical interaction order',
                'residual_rule':'A @ [E_first_keV,E_last_keV] - y',
                'baseline_rule':'No subtraction of acquisition_baseline_v. Only the same original two-pole nuisance span is projected out.',
                'onset_support_role':'Original full-context pre-frame partition identity only; no onset prior is inferred or multiplied.',
                'full_sample_count':int(self.codes.size),'flatten_order':'C','units':{'y':'dimensionless','A':'1/keV'},
                'exact_adc_likelihood':False},
            'original_terminal_energy_coordinate_used':False,'original_selected_atom_used':False,
            'y_sha256':None if y is None else basis_response._array_sha(y),
            'A_sha256':None if A is None else basis_response._array_sha(A),'scope':SCOPE}
        result={'kind':KIND,'status':'available_native_energy_guide_input' if y is not None and A is not None else
            'unknown_native_energy_guide_input','reason':reason,'y':y,'A':A,'identity':identity,
            'roster':roster,'roster_binding':roster_binding,'position_time_point':point,
            'input_bindings':list(self.files.values()),
            'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__),
                'tools/gegi_photon_chain_adc.py':W.sha(adc.__file__),
                'tools/gegi_photon_chain_basis_response.py':W.sha(basis_response.__file__),
                'tools/gegi_photon_chain_fit.py':W.sha(fit.__file__),
                'tools/gegi_full_context_proposal.py':W.sha(projection.__file__)},
            'new_native':0,'new_target_evaluations':0,'new_scores':0,'new_noise':0,'guide_model_built':False}
        self._inputs[index]=result
        return result
