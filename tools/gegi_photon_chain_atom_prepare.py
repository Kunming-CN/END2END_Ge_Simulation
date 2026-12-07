"""Saved continuous guidance plus complete-current-roster atom preparation.

The independently seeded atom uniforms are saved for every original continuous
index before any per-index atom/target evaluation. The old model's fixed atom is
reference guidance only. Actual rho uses the selected ORIGINAL identity once;
the joint q is q_cont*q_atom. No native, ADC, noise or old selection is run.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import signal
import threading

import numpy as np

import gegi_photon_chain_atom_proposal as atoms
import gegi_photon_chain_proposal_mixture as continuous
import gegi_photon_chain_proposal_prepare as fixed

W = fixed.W
KIND = 'gegi_complete_atom_photon_chain_proposal_preparation_v1'
DECLARATION_KIND = KIND+'_declaration'
ATOM_MEASURE = 'complete_current_original_empirical_roster'
AVAILABLE_STATUS = 'prepared_complete_atom_samples'
UNAVAILABLE_STATUS = 'unavailable_complete_atom_proposal_no_samples'
FAMILY_FIELDS = ('source_mm', 'incident_keV', 'vertex_count', 'branch', 'interaction_order')
SCOPE = ('One explicitly declared source/line/N/order/branch family integrated over the COMPLETE '
    'current original empirical first-atom counting roster and the declared uniform first-onset '
    'model. Saved numerical models only guide q_cont; their reference atom/cells never truncate '
    'the physical family. Joint q=q_cont*q_atom uses the actual full-roster categorical probability, '
    'while rho retains the original physical mass. Every zero/unknown/index and original N remains. '
    'No atom subset, line/source/N/order prior, self-normalization, old selection reuse, full-source '
    'posterior, event recovery or calibrated precision is supplied.')

binding = fixed.binding
bound = fixed.bound
save = fixed.save


def _unknown_atom(uniform, reason, evidence):
    return {'kind':atoms.KIND, 'status':'unknown_conditional_atoms', 'uniform':uniform,
        'policy':atoms.POLICY, 'atom_policy':'complete_atoms', 'roster_complete':False,
        'known_zero_support':False, 'zero_target_cemetery':False, 'roster_sha256':None,
        'q_atom_is_negative_infinity':False,
        'selected_identity':None, 'selected_atom_index':None, 'selected_physical_mass':None,
        'q_atom':None, 'logq_atom':None, 'full_roster':None, 'normalization':None,
        'cdf':None, 'reason':reason, 'support_evidence':evidence}


def _atom_selection(context, family, sample, uniform, prior):
    free = sample['free_vector']; n = family['vertex_count']; branch = family['branch']
    if free is None:
        return _unknown_atom(uniform, 'unavailable_continuous_draw', None)
    values = np.asarray(free, dtype=float); dimension = 3*n+(branch=='escape')+1
    if values.shape!=(dimension,) or not np.isfinite(values).all() or sample['logq_continuous'] is None:
        return _unknown_atom(uniform, 'unavailable_continuous_draw_or_density', None)
    lo, hi = prior['support_ns']
    if not lo <= values[-1] <= hi:
        return atoms.known_zero_cemetery(uniform, reason='outside_declared_uniform_onset_target',
            evidence={'onset_relative_ns':float(values[-1]), 'onset_prior':deepcopy(prior)})
    if context is None:
        return _unknown_atom(uniform, 'unavailable_declared_physical_context', None)
    points = values[:3*n].reshape(n, 3); source = np.asarray(family['source_mm'], dtype=float)
    # These are the existing target's atom-independent zero rules, in its order.
    # Never consult an arbitrary reference atom to manufacture a geometry proof.
    try:
        fixed.chain._clock(source, points)
        if branch=='escape' and values[3*n] < 0.:
            return atoms.known_zero_cemetery(uniform, reason='negative_terminal_deposit_for_every_atom',
                evidence={'last_deposit_keV':float(values[3*n])})
        path = fixed.chain.vertex.arrival.incoming_ge_path(context['crystal'], source, points[0])
        if path['source_region']=='outside_ge':
            if path['geometry_status']!='ge_path_computed':
                return atoms.known_zero_cemetery(uniform, reason='known_zero_first_arrival_for_every_atom', evidence=path)
            normals, offsets = context['crystal']
            outside = [index for index, point in enumerate(points[1:], 1)
                       if float(np.min(offsets-normals@point)) < -1e-9]
            if outside:
                return atoms.known_zero_cemetery(uniform, reason='chain_vertex_outside_ge_for_every_atom',
                    evidence={'outside_vertex_indices':outside, 'vertices_mm':points.tolist(), 'geometry_tolerance_mm':1e-9})
            if context['source_model'] is not None and not context['source_model'].admissible(source):
                return atoms.known_zero_cemetery(uniform, reason='source_outside_canonical_domain_for_every_atom',
                    evidence={'source_mm':source.tolist()})
    except (ValueError, FloatingPointError, OverflowError, W.ControlError) as error:
        return _unknown_atom(uniform, 'unavailable_atom_independent_geometry_or_clock', {'reason':str(error)})
    return atoms.draw_atom(context['kernel'], family['incident_keV'], family['source_mm'], points.tolist(), uniform)


def _saved_preparation(root, declaration, model, family, files):
    """Authenticate the whole named prior preparation, not its selected atoms.

    Old producer hashes remain historical provenance. Only its exact saved
    continuous packet, physical rosters/all-atom proofs and uniforms are reused;
    no previous target evaluation, native input, selected j or score is returned.
    """
    item = declaration.get('saved_atom_preparation')
    if item is None:return None
    W.require('saved_continuous_samples' not in declaration,
              'The named complete atom preparation already binds its continuous packet; do not declare a second packet source.')
    source = W.read(bound(root, item, files)); old_plan = W.read(bound(root, source['plan'], files))
    old_decl = W.read(bound(root, source['declaration'], files)); count = declaration['draw_count']
    W.require(source['kind']==KIND and source['status']==AVAILABLE_STATUS and old_plan['kind']==KIND+'_plan' and
              old_plan['declaration']==source['declaration'] and old_plan['configuration']==old_decl and
              source['target_family']==old_decl['target_family']==family and
              source['original_stratum_denominator']==source['retained_sample_count']==count and
              source['proposal_seed']==source['seed']==old_decl['proposal_seed']==declaration['proposal_seed'] and
              source['atom_seed']==old_decl['atom_seed']==declaration['atom_seed'] and
              source['mixture_model']==old_decl['mixture_model']==declaration['mixture_model'] and
              all(old_decl[key]==declaration[key] for key in ('physical_context_experiment', 'geometry', 'native_request')),
              'Reuse one complete same-family/kernel/geometry/continuous-model preparation with its full original seeds and N.')
    saved_model = W.read(bound(root, source['model'], files))
    W.require(saved_model==model and source['continuous_proposal_model_semantic_sha256']==W.digest(model),
              'The saved roster source must retain the exact continuous proposal body, not merely a model label.')
    packet = W.read(bound(root, source['continuous_proposal_samples'], files))
    joint = W.read(bound(root, source['proposal_samples'], files))
    uniforms = W.read(bound(root, source['atom_uniforms'], files))
    uniform_plan = source.get('atom_uniform_source_plan', source['plan'])
    original_plan = W.read(bound(root, uniform_plan, files))
    W.require(original_plan['kind']==KIND+'_plan' and uniforms['kind']==KIND+'_atom_uniforms' and
              uniforms['plan']==uniform_plan and uniforms['seed']==original_plan['configuration']['atom_seed']==declaration['atom_seed'] and
              uniforms['declared_samples']==original_plan['configuration']['draw_count']==count and
              len(uniforms['uniforms'])==count and all(type(u) in (int,float) and math.isfinite(u) and 0.<=u<1. for u in uniforms['uniforms']) and
              source['artifacts']['atom-uniforms']==source['atom_uniforms'] and
              source['artifacts']['samples']==source['proposal_samples'] and
              source['artifacts']['continuous-samples']==source['continuous_proposal_samples'] and
              joint['plan']==source['plan'] and joint['atom_uniforms']==source['atom_uniforms'] and
              joint['continuous_proposal_samples']==source['continuous_proposal_samples'] and
              joint['declared_samples']==count and joint['seed']==declaration['proposal_seed'] and joint['atom_seed']==declaration['atom_seed'] and
              len(source['records'])==len(joint['samples'])==len(packet['samples'])==count,
              'Bind the genuine saved uniform plan, complete packet and every original index; never redraw or relabel the atom RNG.')
    evidence = []
    for index, (spec, sample, continuous_sample) in enumerate(zip(source['records'], joint['samples'], packet['samples'], strict=True)):
        row = W.read(bound(root, spec['record'], files)); atom = W.read(bound(root, spec['atom_proposal'], files))
        expected_sample = {**deepcopy(continuous_sample), 'continuous_proposal_sample_id':continuous_sample['sample_id'],
            'sample_id':f'{KIND}:{source["plan"]["sha256"]}:{index}',
            'atom_uniform':uniforms['uniforms'][index], 'atom_uniforms':source['atom_uniforms']}
        expected = {'plan':source['plan'], 'proposal_samples':source['proposal_samples'], 'sample_id':sample['sample_id'],
                    'sample_index':index, 'atom_seed':declaration['atom_seed'], 'uniform':uniforms['uniforms'][index]}
        W.require(spec['sample_index']==continuous_sample['sample_index']==index and sample==expected_sample and
                  row['kind']==KIND+'_sample' and row['plan']==source['plan'] and row['proposal_samples']==source['proposal_samples'] and
                  row['proposal_draw']==sample and row['target_family']==family and row['atom_uniforms']==source['atom_uniforms'] and
                  row['atom_seed']==declaration['atom_seed'] and row['atom_uniform']==uniforms['uniforms'][index] and
                  row['atom_proposal_binding']==spec['atom_proposal'] and
                  atom['kind']==KIND+'_atom_selection' and atom['bindings']==expected and
                  atom['result']['kind'] in (atoms.KIND, atoms.GUIDED_KIND) and atom['result']['atom_policy']=='complete_atoms' and
                  atom['result']['uniform']==uniforms['uniforms'][index],
                  'Retain the entire original saved atom/continuous index and physical evidence without reusing its old chosen atom or target.')
        roster = atom['result']
        if roster.get('roster_complete') is True:
            W.require(continuous_sample['free_vector'] is not None and
                      roster['incident_keV']==family['incident_keV'] and roster['source_mm']==family['source_mm'] and
                      roster['vertex_count']==family['vertex_count'] and
                      roster['vertices_mm']==np.asarray(continuous_sample['free_vector'][:3*family['vertex_count']]).reshape(-1,3).tolist(),
                      'The saved physical roster belongs to these exact original ordered continuous vertices, source and line.')
        evidence.append({'binding':deepcopy(spec['atom_proposal']), 'result':deepcopy(atom['result'])})
    return {'source':deepcopy(item), 'source_plan':deepcopy(source['plan']), 'packet':packet,
        'uniforms':uniforms, 'atom_uniforms':deepcopy(source['atom_uniforms']),
        'uniform_source_plan':deepcopy(uniform_plan), 'evidence':evidence}


def _saved_atom_selection(saved, sample, prior):
    """Reuse physical evidence with the same u, applying this declared time support."""
    uniform = sample['atom_uniform']; free = sample['free_vector']
    if free is None or sample['logq_continuous'] is None:
        return _unknown_atom(uniform, 'unavailable_saved_continuous_draw_or_density', None)
    onset = free[-1]; lo, hi = prior['support_ns']
    if not lo<=onset<=hi:
        return atoms.known_zero_cemetery(uniform, reason='outside_declared_uniform_onset_target',
            evidence={'onset_relative_ns':onset, 'onset_prior':deepcopy(prior)})
    if saved.get('status')==atoms.CEMETERY and saved.get('reason')=='outside_declared_uniform_onset_target':
        return _unknown_atom(uniform, 'Saved time-only zero proof does not cover this target support; no physical roster was saved.',
                             deepcopy(saved.get('support_evidence')))
    return saved


def _record(root, declaration, model, family, sample, selection, atom_binding, context, request, context_error, width):
    """Use one actual per-row identity; the numerical model hash is not changed."""
    selected = selection['status']=='sampled_complete_original_atom'
    # This is an explicit row parameter object for the old single-point helper,
    # NOT a forged model or a declaration that its saved q has changed atom.
    parameters = {'stratum':{**deepcopy(model['stratum']), 'atom_identity':deepcopy(selection['selected_identity'])},
        'original_trigger_id':model['original_trigger_id'], 'identity':deepcopy(model['identity']),
        'target_provenance':deepcopy(model['target_provenance']), 'target_model':deepcopy(model['target_model']),
        'components':[{'model':deepcopy(row['model'])} for row in model['components']],
        'proposal_source_kind':model['proposal_source_kind']}
    row = fixed._record(sample, parameters, declaration, context if selected else None,
                        request if selected else None, context_error, width)
    reference = fixed._source_provenance(declaration, model)
    row.update(kind=KIND+'_sample', stratum=deepcopy(family), target_family=deepcopy(family),
        fit_complete=None, saved_case_complete=None, guidance_reference=reference,
        reference_target_model=deepcopy(model['target_model']),
        atom_seed=declaration['atom_seed'], atom_uniform=sample['atom_uniform'],
        atom_uniforms=deepcopy(sample['atom_uniforms']), atom_proposal_binding=deepcopy(atom_binding),
        atom_proposal_status=selection['status'], selected_atom_identity=deepcopy(selection['selected_identity']),
        selected_atom_index=selection['selected_atom_index'],
        selected_physical_atom_mass=selection.get('selected_physical_mass'),
        q_atom=selection['q_atom'], logq_atom=selection['logq_atom'], logq_joint=None,
        atom_normalization=deepcopy(selection.get('normalization')),
        atom_measure=ATOM_MEASURE)
    if 'atom_guidance' in declaration:row['atom_guidance'] = deepcopy(declaration['atom_guidance'])
    if 'saved_atom_preparation' in declaration:row['roster_source_preparation'] = deepcopy(declaration['saved_atom_preparation'])
    logcont, logatom = sample['logq_continuous'], selection['logq_atom']
    knownq = all(type(value) in (int, float) and math.isfinite(value) for value in (logcont, logatom))
    if knownq:
        joint = logcont+logatom
        knownq = math.isfinite(joint)
        if knownq:row['logq_joint'] = joint
    if selection['status']=='known_zero_cemetery':
        row.update(importance=fixed._zero(selection.get('reason', 'known_zero_complete_atom_family'), row['logq_joint']),
            physical_evaluation_status='not_evaluated_known_zero_complete_atom_family',
            native_input={'kind':fixed.chain.NATIVE_KIND, 'status':'not_requested_known_zero_complete_atom_family', 'group':None},
            native_status='not_requested_known_zero_complete_atom_family')
    elif not selected:
        row.update(importance=fixed._unknown('unknown_complete_conditional_atom_proposal'),
            physical_evaluation_status='not_evaluated_unknown_conditional_atoms',
            native_input={'kind':fixed.chain.NATIVE_KIND, 'status':'unknown_complete_conditional_atoms', 'group':None},
            native_status='unknown_complete_conditional_atoms')
    elif row['physical_branch_density'] is not None and row['target_flags'] is not None:
        row['importance'] = fixed._weight(row['physical_branch_density'], row['target_flags'], row['logq_joint'], width)
        if not knownq:
            row.update(native_input={'kind':fixed.chain.NATIVE_KIND, 'status':'unknown_joint_proposal_density', 'group':None},
                       native_status='unknown_joint_proposal_density')
    row['importance_measure'] = ('Original rho_j times declared 1/onset_width, divided by q_cont and actual complete-roster '
        + ('guided q_j.' if 'atom_guidance' in declaration else 'q_j=p_j/fsum(all original p).')
        + ' Physical p_j is not rewritten, divided out by hand or multiplied by S again.')
    return row


def request_stop(root, output):
    root, output = Path(root).resolve(), Path(output).resolve(); path = output/'plan.json'
    W.require(root==W.ROOT and output.is_relative_to(root/'.local') and W.read(path)['kind']==KIND+'_plan',
              'Stop this declared complete-atom preparation.')
    item = binding(root, path); save(output/'STOP.json', {'kind':KIND+'_stop', 'plan':item})
    return {'kind':KIND, 'status':'stop_requested', 'plan':item}


def prepare(root, declaration_path, output, *, resume=False, stop=None):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(root==W.ROOT and declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output!=root/'.local', 'Use a separate complete-atom preparation in this existing project.')
    declared = binding(root, declaration_path); declaration = W.read(declaration_path)
    family = declaration['target_family']; prior = declaration['onset_prior']; count = declaration['draw_count']
    seed, atom_seed = declaration['proposal_seed'], declaration['atom_seed']; support = prior['support_ns']
    source = np.asarray(family['source_mm'], dtype=float)
    W.require(declaration.get('kind')==DECLARATION_KIND and type(count) is int and count>0 and
              all(type(value) is int and 0<=value<2**64 for value in (seed, atom_seed)) and seed!=atom_seed and
              set(family)=={'atom_measure', *FAMILY_FIELDS} and family['atom_measure']==ATOM_MEASURE and
              source.shape==(3,) and np.isfinite(source).all() and type(family['incident_keV']) in (int,float) and
              math.isfinite(family['incident_keV']) and family['incident_keV']>0 and
              type(family['vertex_count']) is int and family['vertex_count']>=2 and
              family['branch'] in ('absorption', 'escape') and sorted(family['interaction_order'])==list(range(family['vertex_count'])) and
              'atom_identity' not in family and prior['kind']==fixed.ONSET_KIND and len(support)==2 and
              all(type(value) in (int,float) and math.isfinite(value) for value in support) and support[0]<support[1] and
              type(declaration['source_id']) is str and declaration['source_id'] and type(declaration['group_id']) is int and
              declaration['group_id']>=0 and type(declaration['horizon_ns']) in (int,float) and
              math.isfinite(declaration['horizon_ns']) and declaration['horizon_ns']>0 and
              type(declaration['azimuth_samples']) is int and declaration['azimuth_samples']>0 and
              all(key not in declaration for key in ('fit_complete', 'saved_case_complete', 'df', 'scale_multiplier')),
              'Declare one complete-current-roster family, existing continuous mixture, independent seeds and full physical/native metadata.')
    width = support[1]-support[0]; W.require(math.isfinite(width) and width>0, 'Use a finite positive declared time width.')
    files = {declared['ref']:declared}; model = W.read(bound(root, declaration['mixture_model'], files))
    W.require((model['kind']==continuous.KIND and model['proposal_source_kind']=='declared_continuous_model_mixture') or
              (model['kind']==continuous.MIXED_KIND and model['proposal_source_kind']==continuous.MIXED_SOURCE_KIND),
              'Use the exact saved continuous guidance mixture, without rebuilding its numerical model.')
    if model.get('stratum') is not None:
        W.require(all(family[key]==model['stratum'][key] for key in FAMILY_FIELDS),
                  'The complete atom family changes only the counting measure, never source, line, N, branch or order.')
    for item in model['input_bindings']:bound(root, item, files)
    for ref, digest in model['source_sha256'].items():bound(root, {'ref':ref, 'sha256':digest}, files)
    reused = _saved_preparation(root, declaration, model, family, files)
    guide = guidance = None
    if 'atom_guidance' in declaration:
        import gegi_photon_chain_atom_guidance as guidance
        settings = declaration['atom_guidance']; fraction = settings['physical_mass_fraction']
        W.require(set(settings)=={'model', 'physical_mass_fraction'} and type(fraction) in (int,float) and
                  math.isfinite(fraction) and 0.<fraction<=1.,
                  'Bind one saved energy-guidance model and explicitly declare its positive numerical physical-mass fraction <=1.')
        guide = W.read(bound(root, settings['model'], files))
        W.require(guide['kind']==guidance.KIND+'_model', 'Use the explicitly saved full9 complete-roster energy-guidance model.')
        for item in guide['input_bindings']:bound(root, item, files)
        if guide['status']==guidance.MODEL_AVAILABLE:
            W.require(guide['compatibility_contract']==model['compatibility_contract'] and
                      all(guide['source_family'][key]==family[key] for key in ('source_mm', 'incident_keV', 'vertex_count', 'branch')),
                      'Energy guidance must retain the actual source/line/N/branch and original ADC/native/geometry/first-onset contract.')
    versions = fixed.sources(root, continuous)
    for module in (fixed, atoms):versions['tools/'+Path(module.__file__).name] = W.sha(module.__file__)
    if guidance is not None:
        versions['tools/'+Path(guidance.__file__).name] = W.sha(guidance.__file__)
        versions['tools/gegi_measured_conditional_atom_proposal.py'] = W.sha(root/'tools/gegi_measured_conditional_atom_proposal.py')
        versions['tools/gegi_latent_history_proposal.py'] = W.sha(root/'tools/gegi_latent_history_proposal.py')
    for name in ('gegi_photon_chain_atom_prepare.py', 'gegi_empirical_atom_anchors.py', 'gegi_compton_energy_kernel.py'):
        versions['tools/'+name] = W.sha(root/'tools'/name)
    plan = {'kind':KIND+'_plan', 'declaration':declared, 'configuration':deepcopy(declaration),
        'target_family':deepcopy(family), 'mixture_model':deepcopy(declaration['mixture_model']),
        'reference_target_model':deepcopy(model['target_model']),
        'guidance_reference':fixed._source_provenance(declaration, model),
        'source_sha256':versions, 'scope':SCOPE}
    if reused is not None:
        plan.update(saved_atom_preparation=deepcopy(declaration['saved_atom_preparation']),
                    atom_uniform_source_plan=deepcopy(reused['uniform_source_plan']), input_bindings=list(files.values()))
    if guide is not None:plan['atom_guidance'] = deepcopy(declaration['atom_guidance'])
    save(output/'plan.json', plan); plan_binding = binding(root, output/'plan.json')
    if (output/'result.json').exists():
        result = W.read(output/'result.json'); W.require(result['plan']==plan_binding, 'Preserve a different complete-atom preparation.')
        for item in result['artifacts'].values():bound(root, item, {})
        return {'kind':KIND, 'status':result['status'], 'result':binding(root, output/'result.json'), 'reused_saved_preparation':True}
    marker = output/'STOP.json'
    if marker.exists():
        W.require(W.read(marker)['plan']==plan_binding, 'The atom-preparation stop marker belongs to another plan.')
        if resume:marker.unlink()
    def boundary():
        if marker.exists():W.require(W.read(marker)['plan']==plan_binding, 'The stop marker changed its plan.')
        return marker.exists() or (stop is not None and stop())
    if boundary():return {'kind':KIND, 'status':'stopped_before_preparation', 'plan':plan_binding}
    save(output/'model.json', model); artifacts = {'model':binding(root, output/'model.json')}
    available = ((model['kind']==continuous.KIND and model['status']==continuous.AVAILABLE) or
                 (model['kind']==continuous.MIXED_KIND and model['status']==continuous.MIXED_AVAILABLE))
    records = []; packet_binding = cont_binding = atom_binding = None
    if available:
        path = output/'continuous-proposal-samples.json'
        if reused is not None or 'saved_continuous_samples' in declaration:
            original_packet = reused['packet'] if reused is not None else W.read(bound(root, declaration['saved_continuous_samples'], files))
            if path.exists():
                packet = W.read(path)
                W.require(packet==original_packet, 'Keep the complete explicitly bound original continuous packet without relabeling its RNG or seed.')
            else:packet = original_packet; save(path, packet)
        elif path.exists():packet = W.read(path)
        else:packet = continuous.sample(model, count, seed); save(path, packet)
        expected_packet_kind = model['kind']+'_samples'; semantic_digest = W.digest(model)
        W.require(packet['kind']==expected_packet_kind and packet['proposal']==model and
                  packet['proposal_sha256']==semantic_digest and packet['declared_samples']==count and packet['seed']==seed and
                  len(packet['samples'])==count and [row['sample_index'] for row in packet['samples']]==list(range(count)) and
                  all(row['seed']==seed and row['proposal_sha256']==semantic_digest and
                      (row['logq_continuous'] is None or type(row['logq_continuous']) in (int,float) and
                       math.isfinite(row['logq_continuous'])) for row in packet['samples']),
                  'Retain every original continuous sample without model reconstruction, filtering or redrawing.')
        cont_binding = binding(root, path); artifacts['continuous-samples'] = cont_binding
        path = output/'atom-uniforms.json'
        if reused is not None:uniforms = reused['uniforms']
        elif path.exists():uniforms = W.read(path)
        else:
            rng = np.random.Generator(np.random.PCG64(atom_seed)); before = deepcopy(rng.bit_generator.state)
            uniforms = {'kind':KIND+'_atom_uniforms', 'plan':plan_binding, 'seed':atom_seed, 'declared_samples':count,
                'rng_kind':'numpy.random.PCG64', 'numpy_version':np.__version__, 'rng_before':before,
                'uniforms':rng.random(count).tolist(), 'rng_after':deepcopy(rng.bit_generator.state)}
            save(path, uniforms)
        uniform_plan = plan_binding if reused is None else reused['uniform_source_plan']
        W.require(uniforms['plan']==uniform_plan and uniforms['seed']==atom_seed and uniforms['declared_samples']==count and
                  len(uniforms['uniforms'])==count and all(0.<=value<1. for value in uniforms['uniforms']),
                  'Use the exact independently declared per-original-index atom uniforms; never redraw on zero or unknown support.')
        atom_binding = binding(root, path) if reused is None else reused['atom_uniforms']
        artifacts['atom-uniforms'] = atom_binding
        samples = [{**deepcopy(sample), 'continuous_proposal_sample_id':sample['sample_id'],
                    'sample_id':f'{KIND}:{plan_binding["sha256"]}:{sample["sample_index"]}',
                    'atom_uniform':uniforms['uniforms'][sample['sample_index']], 'atom_uniforms':atom_binding}
                   for sample in packet['samples']]
        joint = {'kind':KIND+'_samples', 'plan':plan_binding, 'declared_samples':count, 'seed':seed, 'atom_seed':atom_seed,
            'continuous_proposal_samples':cont_binding, 'atom_uniforms':atom_binding, 'samples':samples}
        save(output/'proposal-samples.json', joint); packet_binding = binding(root, output/'proposal-samples.json')
        artifacts['samples'] = packet_binding; context = request = None; context_error = None
        try:
            context, request, summary = fixed._context(root, declaration, model, files)
            summary['reference_atom_identity_validation'] = summary.pop('atom_identity_validation')
            summary.update(target_family=deepcopy(family), atom_measure=ATOM_MEASURE,
                           scope='Reference numerical-model context only; its fixed atom is not this complete-roster target.')
        except (OSError, ValueError, KeyError, StopIteration, W.ControlError) as error:
            context_error = {'status':'unavailable_declared_physical_context', 'error_type':type(error).__name__, 'reason':str(error)}
            summary = context_error
        save(output/'physical-context.json', summary); artifacts['physical-context'] = binding(root, output/'physical-context.json')
        for sample in samples:
            if boundary():return {'kind':KIND, 'status':'stopped_at_original_index_boundary', 'plan':plan_binding, 'completed_samples':len(records)}
            index = sample['sample_index']; path = output/'atoms'/('sample-'+str(index).zfill(8)+'.json')
            basis = {'plan':plan_binding, 'proposal_samples':packet_binding, 'sample_id':sample['sample_id'],
                     'sample_index':index, 'atom_seed':atom_seed, 'uniform':sample['atom_uniform']}
            if path.exists():selected = W.read(path); W.require(selected['bindings']==basis, 'Saved atom selection belongs to another original draw.')
            else:
                evidence = (_atom_selection(context, family, sample, sample['atom_uniform'], prior) if reused is None else
                            _saved_atom_selection(reused['evidence'][index]['result'], sample, prior))
                if guide is not None:
                    if evidence.get('status')==atoms.CEMETERY:
                        selection = atoms.select_saved_roster(evidence, sample['atom_uniform'])
                    else:
                        distribution = (guidance.distribution(guide, evidence, sample['free_vector'],
                            physical_mass_fraction=declaration['atom_guidance']['physical_mass_fraction'])
                            if evidence.get('roster_complete') is True and evidence.get('full_roster') else
                            {'status':'unknown_complete_atom_guidance', 'reason':'No complete saved physical roster; no regeneration or fallback.', 'atoms':[]})
                        selection = atoms.select_saved_roster(evidence, sample['atom_uniform'], guidance_distribution=distribution)
                elif reused is not None:selection = atoms.select_saved_roster(evidence, sample['atom_uniform'])
                else:selection = evidence
                selected = {'kind':KIND+'_atom_selection', 'bindings':basis,
                    'result':selection}
                if guide is not None:selected['atom_guidance'] = deepcopy(declaration['atom_guidance'])
                if reused is not None:
                    selected.update(saved_roster_source=deepcopy(reused['evidence'][index]['binding']),
                                    roster_source_preparation=deepcopy(reused['source']))
                save(path, selected)
            selected_binding = binding(root, path); artifacts['atom-'+str(index)] = selected_binding
            path = output/'records'/('sample-'+str(index).zfill(8)+'.json')
            if path.exists():row = W.read(path)
            else:
                row = _record(root, declaration, model, family, sample, selected['result'], selected_binding,
                              context, request, context_error, width)
                row.update(plan=plan_binding, proposal_samples=packet_binding); save(path, row)
            W.require(row['plan']==plan_binding and row['proposal_samples']==packet_binding and row['proposal_draw']==sample and
                      row['atom_proposal_binding']==selected_binding and row['target_family']==family,
                      'Keep the complete saved continuous/atom identity and its one physical target evaluation.')
            item = binding(root, path); artifacts['sample-'+str(index)] = item
            records.append({'sample_index':index, 'seed':seed, 'atom_seed':atom_seed, 'record':item,
                'target_status':row['importance']['target_status'], 'weight_status':row['importance']['weight_status'],
                'native_status':row['native_status'], 'atom_proposal':selected_binding})
            W.write(output/'progress.json', {'kind':KIND+'_progress', 'plan':plan_binding, 'completed_samples':len(records),
                                           'declared_samples':count, 'status':'preparing_complete_atom_family'})
    result = {'kind':KIND, 'status':AVAILABLE_STATUS if packet_binding is not None else UNAVAILABLE_STATUS,
        'plan':plan_binding, 'declaration':declared, 'fit_complete':None, 'saved_case_complete':None,
        'model':artifacts['model'], 'model_status':model['status'], 'model_reason':model.get('reason'),
        'mixture_model':deepcopy(declaration['mixture_model']), 'reference_target_model':deepcopy(model['target_model']),
        'guidance_reference':fixed._source_provenance(declaration, model), 'proposal_source_kind':model['proposal_source_kind'],
        'target_family':deepcopy(family), 'stratum':deepcopy(family), 'atom_measure':ATOM_MEASURE,
        'original_trigger_id':model.get('original_trigger_id'), 'proposal_samples':packet_binding,
        'continuous_proposal_samples':cont_binding, 'atom_uniforms':atom_binding,
        'saved_continuous_samples':deepcopy(declaration.get('saved_continuous_samples')),
        'continuous_proposal_model_semantic_sha256':W.digest(model),
        'continuous_sampling_mode':('not_sampled_unavailable_model' if not available else
            'reused_exact_saved_atom_preparation_packet' if reused is not None else
            'reused_exact_saved_packet' if 'saved_continuous_samples' in declaration else 'explicit_new_sampling'),
        'onset_prior':deepcopy(prior), 'target_log_onset_density_per_ns':-math.log(width),
        'seed':seed, 'proposal_seed':seed, 'atom_seed':atom_seed, 'declared_draw_count':count,
        'original_stratum_denominator':count, 'retained_sample_count':len(records), 'records':records,
        'measure_contract':{'position_measure':'Product d3r_k in mm^(3N)',
            'terminal_energy_measure':'dE_last in keV' if family['branch']=='escape' else 'none; absorption terminal energy is fixed',
            'onset_measure':'dt in ns with the explicitly declared normalized uniform first-onset prior',
            'atom_measure':'Complete current original empirical roster counting measure, including original zero-mass entries',
            'atom_sampling_rule':'q_j=original p_j/fsum(all original p); rho_j keeps original p_j without an extra S factor',
            'importance_weight_units':'dimensionless', 'self_normalized':False, 'old_selection_denominator_applied':False,
            'cemetery_rule':'A unique zero-target cemetery coordinate is used only with atom-independent all-zero proof; missing support is unknown.'},
        'target_status_counts':dict(Counter(row['target_status'] for row in records)),
        'weight_status_counts':dict(Counter(row['weight_status'] for row in records)),
        'native_status_counts':dict(Counter(row['native_status'] for row in records)),
        'input_bindings':list(files.values()), 'source_sha256':versions, 'artifacts':artifacts,
        'new_native':0, 'new_transport':0, 'new_adc_scores':0, 'new_noise':0, 'source_posterior_computed':False, 'scope':SCOPE}
    if reused is not None:
        result.update(saved_atom_preparation=deepcopy(reused['source']), roster_source_preparation=deepcopy(reused['source']),
            atom_uniform_source_plan=deepcopy(reused['uniform_source_plan']), atom_uniforms_regenerated=False,
            saved_rosters_reused_count=len(reused['evidence']), old_selected_atoms_or_targets_reused=False)
    if guide is not None:
        result.update(atom_guidance=deepcopy(declaration['atom_guidance']), atom_guidance_model_status=guide['status'])
        result['measure_contract']['atom_sampling_rule'] = ('Complete normalized saved full9-energy-guided q_j with explicit positive '
            'physical_mass_fraction and original p_j/S basis; original rho_j retains p_j and receives no extra S factor.')
    W.require(binding(root, declaration_path)==declared, 'The complete atom declaration changed during preparation.')
    save(output/'result.json', result)
    return {'kind':KIND, 'status':result['status'], 'result':binding(root, output/'result.json'),
        'declared_draw_count':count, 'retained_sample_count':len(records), 'new_native':0, 'new_noise':0, 'new_adc_scores':0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'stop')); parser.add_argument('--root', type=Path, default=W.ROOT)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--declaration', type=Path)
    parser.add_argument('--resume', action='store_true'); args = parser.parse_args()
    if args.stage=='stop':result = request_stop(args.root, args.output)
    else:
        W.require(args.declaration is not None, 'Bind the independently declared complete-atom preparation.')
        event = threading.Event(); previous = signal.signal(signal.SIGINT, lambda *_:event.set())
        try:result = prepare(args.root, args.declaration, args.output, resume=args.resume, stop=event.is_set)
        finally:signal.signal(signal.SIGINT, previous)
    print(json.dumps(result, allow_nan=False))


if __name__=='__main__':
    main()
