"""Exact seven-coordinate marginal of existing ordered N2 escape proposals.

The old E_second coordinate is integrated out, not conditioned on or retained
in the new density. Student-t marginals retain df and the corresponding
location/principal scale submatrix. The existing box/ray component has the
explicit normalized uniform E_second conditional on [0, incident_keV); only
that recognized conditional is removed. Mixture masses are copied unchanged.

This module reads saved numerical models. It constructs no old model, fits no
metric, samples no new coordinates, evaluates no physical target and starts no
native/ADC/noise work. Mapping an old packet only records its projected points;
the caller explicitly evaluates logq on those points for a newly declared use.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import gegi_photon_chain_proposal as student
import gegi_photon_chain_proposal_mixture as mixture
import scenario_workflow as W

KIND = 'gegi_photon_chain_position_time_proposal_v1'
AVAILABLE = 'available_normalized_position_time_proposal'
PARAMETER_ORDER = [f'vertex_{site}_{axis}_mm' for site in range(2) for axis in ('x', 'y', 'z')]+['first_interaction_onset_ns']
PARAMETER_UNITS = ['mm']*6+['ns']
SOURCE_ORDER = PARAMETER_ORDER[:-1]+['last_deposit_keV', PARAMETER_ORDER[-1]]
SOURCE_UNITS = ['mm']*6+['keV', 'ns']
KEEP_INDICES = [0, 1, 2, 3, 4, 5, 7]
T_KINDS = (student.KIND, mixture.saved.KIND, mixture.SAVED_DONOR_KIND)
MIXTURE_KINDS = (mixture.KIND, mixture.MIXED_KIND)
SCOPE = ('An exact normalized numerical marginal on ordered xyz_first/xyz_second/first-onset, '
    'against d3r_first d3r_second dt in mm^6 ns. E_second is integrated out. '
    'Original source/target/guide identities, mixture masses and unresolved fit states remain provenance. '
    'No old E_second density, atom or energy prior is inserted; the later joint proposal must use '
    'q7 times its separately normalized conditional (original_atom,E_second) density. '
    'No draw, fit, SVD, target/native/ADC/noise evaluation, source posterior or precision claim is supplied.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value>0.


def _reader(root):
    files = {}; documents = {}
    def bound(item):
        _need(type(item) is dict and set(item)=={'ref', 'sha256'}, 'Use exact saved ref/SHA256 bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path)==item['sha256'], 'A saved marginal input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']]==item, 'One saved marginal input has conflicting hashes')
        return path
    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        _need(type(documents[item['ref']]) is dict, 'A saved proposal input must be a JSON object')
        return documents[item['ref']]
    return bound, read, files


def _contract8(contract):
    _need(contract['vertex_count']==2 and contract['branch']=='escape' and
        contract['parameter_order']==SOURCE_ORDER and contract['parameter_units']==SOURCE_UNITS and
        contract['clock']['external_origin']=='original_trigger' and
        contract['clock']['source_to_first_flight_added'] is False,
        'Marginalize only the existing ordered N2 escape coordinates with the unchanged original-trigger first-onset clock')
    return contract


def _provenance(source):
    names = ('kind', 'status', 'proposal_source_kind', 'target_model', 'target_provenance', 'stratum', 'identity',
        'original_trigger_id', 'source_inputs', 'fit_complete', 'saved_case_complete', 'donor_only',
        'target_model_eligible', 'guidance_origin', 'metric_origin', 'source_fit_status',
        'fit_optimization_status', 'fit_stop_reason', 'linearization_pending', 'source_sha256')
    return {key:deepcopy(source[key]) for key in names if key in source}


def _leaf(source, source_binding, expected_contract, read, bound, versions):
    result = {'status':'unavailable_component', 'source_model':deepcopy(source_binding),
        'source_provenance':_provenance(source), 'source_kind':source.get('kind'), 'marginal':None, 'reason':None}
    try:
        kind = source['kind']
        _need(kind in (*T_KINDS, mixture.PHYSICAL_KIND), 'Unsupported positive proposal component; no component is dropped')
        expected_status = mixture.PHYSICAL_AVAILABLE if kind==mixture.PHYSICAL_KIND else mixture.AVAILABLE
        _need(source['status']==expected_status, 'An unavailable positive component cannot define a normalized marginal')
        _, contract, _ = mixture._metadata(source, read, bound)
        _need(_contract8(contract)==expected_contract, 'The component has another measured-coordinate/native/clock contract')
        if kind in T_KINDS:
            original = mixture._continuous(source)
            center, scale = student._available(original)
            _need(center.shape==(8,) and scale.shape==(8,8) and original['parameter_order']==SOURCE_ORDER and
                original['parameter_units']==SOURCE_UNITS, 'Use the exact finite stored eight-coordinate Student-t scale')
            # A multivariate-t marginal uses a principal scale submatrix, not
            # a Schur complement, conditional df update or a new metric fit.
            child = {'kind':student.KIND, 'status':mixture.AVAILABLE,
                'center':center[KEEP_INDICES].tolist(),
                'student_t_scale_matrix':scale[np.ix_(KEEP_INDICES, KEEP_INDICES)].tolist(),
                'df':deepcopy(original['df']), 'parameter_order':deepcopy(PARAMETER_ORDER),
                'parameter_units':deepcopy(PARAMETER_UNITS)}
            result.update(status='available_component', family='student_t', marginal=child,
                marginalization_rule='Exact multivariate Student-t marginal: same df, location[keep] and scale[keep,keep]; no refactorization/repair/SVD or extra scale multiplier.')
        else:
            import gegi_geometry_history_proposal as geometry
            geo = source['geometry_proposal']; width = geo['incident_keV']
            old_order = ['r1_x_mm','r1_y_mm','r1_z_mm','r2_x_mm','r2_y_mm','r2_z_mm','second_deposit_keV','onset_ns']
            _need(geo['kind']==geometry.KIND and geo['branch']=='escape' and _positive(width) and
                geo['latent_order']==old_order and geo['second_deposit_support_keV']==[0.,width] and
                geo['onset_support_ns']==list(geometry.ONSET_SUPPORT_NS) and
                geo['components']==[{'mass':1.,'kind':'uniform_first_isotropic_ray_uniform_distance'}],
                'Only the existing explicit normalized uniform E_second conditional is integrated; no other energy law is guessed')
            for module in (geometry, geometry.photon):
                ref = Path(module.__file__).resolve().relative_to(Path(__file__).resolve().parents[1]).as_posix()
                digest = W.sha(module.__file__)
                _need(source['source_sha256'].get(ref)==digest,
                    'The saved physical component needs its actual unchanged geometry-density implementation')
                versions[ref] = digest
            result.update(status='available_component', family='box_ray',
                marginal={'source_geometry_proposal':deepcopy(geo), 'integrated_energy_width_keV':width,
                    'representative_energy_keV':0., 'parameter_order':deepcopy(PARAMETER_ORDER),
                    'parameter_units':deepcopy(PARAMETER_UNITS)},
                marginalization_rule='The actual q8 kernel is q7/incident_keV on 0<=E_second<incident_keV. Its normalized energy integral is one; q7 is kernel(E_second=0)+log(incident_keV) in log space. The old sampled energy is never used.',
                removed_conditional={'kind':'normalized_uniform_conditional', 'support_keV':[0.,width],
                    'measure':'dE_second in keV', 'conditional_integral':1., 'target_branch_unchanged':'escape'})
    except (_Unavailable, OSError, KeyError, TypeError, ValueError, W.ControlError) as error:
        result['reason'] = str(error)
    return result


def model(root, source_model_binding):
    """Read one saved q8 (or complete mixture) and return its exact q7 model.

    No old provider constructor, sampler, SVD or density evaluator is called.
    Positive unsupported/unavailable/mismatched components make the WHOLE model
    unavailable; all source rows and original alpha/logalpha values remain.
    """
    root = Path(root).resolve(); bound, read, files = _reader(root)
    versions = {'tools/'+Path(__file__).name:W.sha(__file__),
        'tools/gegi_photon_chain_proposal.py':W.sha(student.__file__),
        'tools/gegi_photon_chain_proposal_mixture.py':W.sha(mixture.__file__),
        'tools/gegi_latent_history_proposal.py':W.sha(Path(__file__).with_name('gegi_latent_history_proposal.py'))}
    result = {'kind':KIND, 'status':'unavailable_position_time_proposal', 'source_model':deepcopy(source_model_binding),
        'source_proposal':None, 'source_model_semantic_sha256':None, 'components':[],
        'dimension':7, 'source_dimension':8, 'parameter_order':deepcopy(PARAMETER_ORDER),
        'parameter_units':deepcopy(PARAMETER_UNITS), 'retained_source_indices':deepcopy(KEEP_INDICES),
        'removed_coordinate':{'source_index':6, 'parameter':'last_deposit_keV', 'unit':'keV',
            'operation':'Marginal integration over the full original numerical E_second support, not conditioning or truncation.'},
        'compatibility_contract':None, 'source_compatibility_contract':None, 'source_provenance':None,
        'guidance_only':True, 'target_model_eligible':False, 'new_draws':0, 'old_model_rebuilt':False,
        'new_metric_fits':0, 'new_scale_factorizations':0, 'density_measure':'d3r_first d3r_second dt in mm^6 ns',
        'future_joint_rule':'q_joint=q7(position_time_point7)*q(original_atom,E_second|position_time_point7); do not divide by old q8 or add an old 1/Ewidth factor.',
        'input_bindings':[], 'source_sha256':versions, 'scope':SCOPE}
    try:
        source = read(source_model_binding); kind = source['kind']
        result.update(source_proposal=deepcopy(source), source_kind=kind,
            source_model_semantic_sha256=W.digest(source), source_provenance=_provenance(source))
        if kind in MIXTURE_KINDS:
            rows = source['components']
            result['components'] = [{key:deepcopy(row[key]) for key in
                ('component_index','model','alpha','logalpha','numerical_weight','component_family','guidance_origin','donor_only','target_model_eligible')
                if key in row} for row in rows]
            for item in result['components']:
                item.update(status='unavailable_component',marginal=None,
                    reason='The complete original mixture must be available before a component marginal is admitted.')
            _need(source['status']==(mixture.AVAILABLE if kind==mixture.KIND else mixture.MIXED_AVAILABLE),
                'The complete original numerical mixture must be available')
            contract = _contract8(source['compatibility_contract'])
            _need(rows and all(row['status']=='available_component' and _positive(row['alpha']) and
                type(row['logalpha']) in (int,float) and math.isfinite(row['logalpha']) for row in rows),
                'Keep every original positive complete-mixture component and exact normalized mass')
            for row,item in zip(rows,result['components'],strict=True):
                try:
                    component = read(row['model'])
                    _need(component==row['component_model'], 'Keep the exact original bound component body')
                    item.update(_leaf(component,row['model'],contract,read,bound,versions))
                except (_Unavailable, OSError, KeyError, TypeError, ValueError, W.ControlError) as error:
                    item.update(status='unavailable_component', reason=str(error), marginal=None)
        else:
            _need(kind in (*T_KINDS,mixture.PHYSICAL_KIND), 'Unsupported saved q8 proposal kind')
            _, contract, _ = mixture._metadata(source,read,bound); contract = _contract8(contract)
            result['components'] = [{'component_index':0,'model':deepcopy(source_model_binding),'alpha':1.,'logalpha':0.,
                **_leaf(source,source_model_binding,contract,read,bound,versions)}]
        result.update(source_compatibility_contract=deepcopy(contract), compatibility_contract=deepcopy(contract))
        result['compatibility_contract'].update(parameter_order=deepcopy(PARAMETER_ORDER), parameter_units=deepcopy(PARAMETER_UNITS))
        _need(result['components'] and all(row['status']=='available_component' for row in result['components']),
            'The whole marginal is unavailable; no positive component is dropped or renormalized')
        result.update(status=AVAILABLE,
            mixture_mass_rule='Original alpha/logalpha copied unchanged; exact marginal q7=sum(alpha_i*q7_i), without subset or accepted-draw normalization.')
    except (_Unavailable, OSError, KeyError, TypeError, ValueError, W.ControlError) as error:
        result['reason'] = str(error)
    return {**result,'input_bindings':list(files.values()),'source_sha256':versions}


def logq(position_time_model, point7):
    """Normalized log q7 in mm^-6 ns^-1, never the original eight-D density."""
    if position_time_model.get('kind')!=KIND or position_time_model.get('status')!=AVAILABLE:
        raise ValueError('Use the complete available normalized position/time marginal')
    point = np.asarray(point7,dtype=float)
    if point.shape!=(7,) or not np.isfinite(point).all():
        raise ValueError('Evaluate the declared six ordered xyz coordinates and original relative first onset')
    terms = []
    for row in position_time_model['components']:
        if row['status']!='available_component' or not _positive(row['alpha']):
            raise ValueError('Every original positive component is required for the complete marginal q')
        if row['family']=='student_t':
            value = student.logq(row['marginal'],point)
        elif row['family']=='box_ray':
            import gegi_geometry_history_proposal as geometry
            child = row['marginal']; full = point[:6].tolist()+[child['representative_energy_keV'],float(point[-1])]
            value = float(geometry.logq(child['source_geometry_proposal'],full))
            if value!=-math.inf:value += math.log(child['integrated_energy_width_keV'])
        else:
            raise ValueError('Unsupported marginal component; do not substitute or drop its mass')
        if not math.isfinite(value) and not (row['family']=='box_ray' and value==-math.inf):
            raise ValueError('A marginal component density is numerically unavailable, not a physical zero')
        terms.append(row['logalpha']+value)
    finite = [value for value in terms if math.isfinite(value)]
    if not finite:return -math.inf
    largest = max(finite)
    return largest+math.log(math.fsum(math.exp(value-largest) for value in finite))


def map_saved_packet(root, packet_binding, position_time_model_binding):
    """Project ALL original saved draws, with no constructor/logq/RNG calls.

    Old E_second and old q8 are diagnostic fields only. q7 remains explicitly
    unevaluated so a future declared joint computation cannot reuse old q8 by
    accidentally reading a generic logq_continuous/free_vector field.
    """
    root = Path(root).resolve(); _,read,files = _reader(root)
    marginal = read(position_time_model_binding); packet = read(packet_binding)
    _need(marginal['kind']==KIND and marginal['status']==AVAILABLE and marginal['dimension']==7 and
        marginal['source_dimension']==8 and marginal['retained_source_indices']==KEEP_INDICES and
        marginal['parameter_order']==PARAMETER_ORDER and marginal['parameter_units']==PARAMETER_UNITS,
        'Bind the available exact q7 model in its declared six-position/first-onset coordinates')
    original = read(marginal['source_model'])
    _need(original==marginal['source_proposal']==packet['proposal'] and
        packet['kind']==original['kind']+'_samples' and
        packet['proposal_sha256']==marginal['source_model_semantic_sha256'] and
        packet['declared_samples']==len(packet['samples']) and
        [row['sample_index'] for row in packet['samples']]==list(range(packet['declared_samples'])),
        'Map the exact original complete packet/model, not new or approximately equal fitted proposal parameters')
    rows = []
    for source in packet['samples']:
        _need(source['seed']==packet['seed'] and source['proposal_sha256']==packet['proposal_sha256'],
            'Keep every original sample seed/model/index, including numerical failures')
        free = source['free_vector']; point = None
        if type(free) is list and len(free)==8 and all(type(free[index]) in (int,float) and math.isfinite(free[index]) for index in KEEP_INDICES):
            point = [deepcopy(free[index]) for index in KEEP_INDICES]
        rows.append({'sample_index':source['sample_index'],'sample_id':source['sample_id'],'seed':source['seed'],
            'status':'mapped_original_coordinates' if point is not None else 'unknown_original_position_time_coordinates',
            'position_time_point7':point,'position_time_logq':None,'position_time_density_status':'not_evaluated',
            'source_sample_status':source['status'],'source_free_vector8':deepcopy(free),
            'removed_second_deposit_keV':deepcopy(free[6]) if type(free) is list and len(free)==8 else None,
            'source_logq8_diagnostic_not_position_time_density':source['logq_continuous'],
            'source_sample':deepcopy(source)})
    return {'kind':KIND+'_mapped_samples','status':'mapped_saved_coordinates_density_not_evaluated',
        'source_packet':deepcopy(packet_binding),'position_time_model':deepcopy(position_time_model_binding),
        'source_model':deepcopy(marginal['source_model']),'declared_samples':packet['declared_samples'],
        'original_stratum_denominator':packet['declared_samples'],'seed':packet['seed'],
        'parameter_order':deepcopy(PARAMETER_ORDER),'parameter_units':deepcopy(PARAMETER_UNITS),
        'retained_source_indices':deepcopy(KEEP_INDICES),'removed_coordinate':deepcopy(marginal['removed_coordinate']),
        'source_compatibility_contract':deepcopy(marginal['source_compatibility_contract']),
        'compatibility_contract':deepcopy(marginal['compatibility_contract']),
        'source_provenance':deepcopy(marginal['source_provenance']),
        'source_rng_evidence':{key:deepcopy(packet[key]) for key in ('rng_kind','rng_before','rng_after') if key in packet},
        'samples':rows,'input_bindings':list(files.values()),'new_draws':0,'new_density_evaluations':0,
        'reuse_rule':'Same original coordinate draws and first-onset clock, not an independent replicate. Old E_second and q8 are not terms in q7.',
        'scope':SCOPE}
