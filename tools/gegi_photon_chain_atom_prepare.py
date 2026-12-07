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
        'q_j=p_j/fsum(all original p). Physical p_j is not rewritten, divided out by hand or multiplied by S again.')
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
    versions = fixed.sources(root, continuous)
    for module in (fixed, atoms):versions['tools/'+Path(module.__file__).name] = W.sha(module.__file__)
    for name in ('gegi_photon_chain_atom_prepare.py', 'gegi_empirical_atom_anchors.py', 'gegi_compton_energy_kernel.py'):
        versions['tools/'+name] = W.sha(root/'tools'/name)
    plan = {'kind':KIND+'_plan', 'declaration':declared, 'configuration':deepcopy(declaration),
        'target_family':deepcopy(family), 'mixture_model':deepcopy(declaration['mixture_model']),
        'reference_target_model':deepcopy(model['target_model']),
        'guidance_reference':fixed._source_provenance(declaration, model),
        'source_sha256':versions, 'scope':SCOPE}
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
        if 'saved_continuous_samples' in declaration:
            original_packet = W.read(bound(root, declaration['saved_continuous_samples'], files))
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
        if path.exists():uniforms = W.read(path)
        else:
            rng = np.random.Generator(np.random.PCG64(atom_seed)); before = deepcopy(rng.bit_generator.state)
            uniforms = {'kind':KIND+'_atom_uniforms', 'plan':plan_binding, 'seed':atom_seed, 'declared_samples':count,
                'rng_kind':'numpy.random.PCG64', 'numpy_version':np.__version__, 'rng_before':before,
                'uniforms':rng.random(count).tolist(), 'rng_after':deepcopy(rng.bit_generator.state)}
            save(path, uniforms)
        W.require(uniforms['plan']==plan_binding and uniforms['seed']==atom_seed and uniforms['declared_samples']==count and
                  len(uniforms['uniforms'])==count and all(0.<=value<1. for value in uniforms['uniforms']),
                  'Use the exact independently declared per-original-index atom uniforms; never redraw on zero or unknown support.')
        atom_binding = binding(root, path); artifacts['atom-uniforms'] = atom_binding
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
                selected = {'kind':KIND+'_atom_selection', 'bindings':basis,
                    'result':_atom_selection(context, family, sample, sample['atom_uniform'], prior)}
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
