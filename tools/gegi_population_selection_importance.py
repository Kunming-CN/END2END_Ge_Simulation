"""Exact translated-Gaussian IS for the unchanged quiet-start union selector.

For one complete union analog vector v, p=N(mu,sigma^2 I), g=N(y,sigma^2 I)
with y=observed signed codes*LSB, and q=alpha*p+(1-alpha)*g. One global
component label is drawn per entire union, never per contact/sample. With
z=(v-mu)/sigma and Delta=(y-mu)/sigma,
log(g/p)=Delta.z-||Delta||^2/2 and log(p/q)=-logaddexp(log(alpha),
log(1-alpha)+log(g/p)). Every original Gaussian noise vector has support and
0<p/q<=1/alpha. Quantization and every original anchor selector are unchanged.

This is ordinary weighted noise integration, not observed-bin truncation,
K/M, self-normalization, a population proposal, source accuracy or coverage.
Importing this module never draws noise, scores ADC bins or starts native work.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_population_joint_adc as joint_module
import scenario_workflow as W

KIND = 'gegi_population_union_noise_importance_selection_v1'
DECLARATION_KIND = 'gegi_population_union_noise_importance_declaration_v1'
PROPOSAL_KIND = 'gaussian_floor_observed_union_shift_v1'
NOISE_DOMAIN = 0x4E53494D
SCOPE = ('Ordinary importance integration of the original given-population quiet-start '
    'union-ADC selector. The population, analog response, all original ADC variables, '
    'fixed acquisition covariates and anchor intersection are unchanged. The observed '
    'ADC guides only a normalized full-space sampling proposal, never the physical '
    'noise or selection law. Every declared draw remains in the denominator. Weighted '
    'finite estimates and unknown-completion envelopes are not confidence intervals, '
    'true-zero proofs, source precision or uncertainty coverage. Old noise is not reused.')


def _binding(root, path):
    path = Path(path).resolve()
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _new_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = W.encoded(value)+b'\n'
    if path.exists():W.require(path.read_bytes() == body, 'Keep the original noise-IS declaration/checkpoint: '+str(path))
    else:
        with path.open('xb') as stream:stream.write(body)


def _logsum(values):
    values = [value for value in values if value is not None]
    if not values:return None
    largest = max(values)
    return largest+math.log(math.fsum(math.exp(value-largest) for value in values))


def _stopped(stop):
    return bool(stop() if callable(stop) else stop.is_set()) if stop is not None else False


def proposal_description(context, *, floor_mass, guide_scale=1.):
    """Describe a fixed normalized proposal without evaluating or drawing noise."""
    W.require(type(floor_mass) in (int, float) and math.isfinite(floor_mass) and 0. < floor_mass < 1.,
        'Declare a strictly positive original-Gaussian mixture floor below one.')
    W.require(type(guide_scale) in (int, float) and guide_scale == 1.,
        'This translated-noise proposal retains the original sigma; guide_scale must equal one.')
    W.require(isinstance(context, joint_module.JointPopulationADC), 'Use the original authenticated quiet-start union target.')
    sigma = joint_module.kernel.SIGMA_V
    W.require(context.contract['noise_sigma_V'] == sigma and sigma > 0. and
        joint_module.digital._PROFILE['optional_noise_method'] ==
            'Independent Gaussian pre-ADC sample noise with a per-contact seeded PCG64 stream.',
        'The exact proposal requires the declared independent pre-ADC Gaussian law, without added quantization variance.')
    guide = np.asarray(context.observation['codes'], dtype=float)*joint_module.digital._LSB_V
    return {'kind': PROPOSAL_KIND, 'floor_mass': float(floor_mass), 'guide_scale': 1., 'noise_sigma_V': sigma,
        'dimension': int(guide.size), 'full_shape': list(guide.shape),
        'guide_center_rule': 'Original observed signed union codes times the original LSB; finite centers also at ADC rails, with no bin truncation.',
        'guide_mean_V_sha256': joint_module.known._array_sha(guide),
        'physical_mean_V_sha256': None if context.mean is None else joint_module.known._array_sha(context.mean),
        'mixture_label_scope': 'One global label for the complete deduplicated union vector.',
        'log_weight_upper_bound': -math.log(floor_mass),
        'density_rule': 'q(v)=alpha*N(v;physical_mean,sigma^2 I)+(1-alpha)*N(v;observed_codes*LSB,sigma^2 I)',
        'support': 'Full real analog union space with positive original-Gaussian floor; original clipping/rounding follows the draw.'}


def _moments(rows, count, complete):
    selected = [row['log_weight'] for row in rows if row['selected_at_all_original_anchors'] is True]
    unknown = [row['log_weight'] for row in rows if row['selected_at_all_original_anchors'] is None]
    second = _logsum([2.*value for value in selected])
    result = {'status': 'unavailable', 'log_known_second_moment': None if second is None else second-math.log(count),
        'log_unknown_second_moment': None,
        'log_variance_of_known_estimate': None, 'log_known_part_mcse': None,
        'empirical_variance_zero': None, 'declared_draws': count,
        'scope': 'Iid weighted-noise sample variance divided by N, not a binomial error. Known-part evidence only when selector unknowns remain; do not add this again to outer paired-population variance.'}
    u2 = _logsum([2.*value for value in unknown])
    result['log_unknown_second_moment'] = None if u2 is None else u2-math.log(count)
    if not complete or count < 2:
        result['reason'] = 'Complete declared draws and N>=2 are required for a sample-variance estimate.'
        return result
    if not selected:
        result.update(empirical_variance_zero=True, reason='No selected draw; zero observed weighted contributions do not establish zero selection probability or exact noise precision.')
        return result
    scale = max(selected)
    values = [math.exp(row['log_weight']-scale) if row['selected_at_all_original_anchors'] is True else 0. for row in rows]
    mean = math.fsum(values)/count
    ss = math.fsum((value-mean)**2 for value in values)
    result['empirical_variance_zero'] = ss == 0.
    if ss == 0.:
        result['reason'] = 'Zero empirical weighted variance does not establish exact noise precision.'
        return result
    log_variance = 2.*scale+math.log(ss)-math.log(count)-math.log(count-1)
    result.update(status='available_empirical_weighted_known_part', log_variance_of_known_estimate=log_variance,
        log_known_part_mcse=.5*log_variance, full_target_mcse_status='unavailable_selector_unknowns' if unknown else 'same_as_known_part')
    return result


def _summary(context, rows, *, count, seed, proposal, complete, new_draws, restored):
    known = [row['log_weight'] for row in rows if row['selected_at_all_original_anchors'] is True]
    unknown = [row['log_weight'] for row in rows if row['selected_at_all_original_anchors'] is None]
    remaining = count-len(rows)
    if remaining:unknown.append(math.log(remaining)-math.log(proposal['floor_mass']))
    logn = math.log(count)
    def average(values):
        total = _logsum(values)
        return None if total is None else total-logn
    value = context._base()
    value.update(kind=KIND, status=('completed_with_unknown_selection' if any(
        row['selected_at_all_original_anchors'] is None for row in rows) else 'completed_weighted_joint_selection') if complete else 'stopped',
        proposal=deepcopy(proposal), declared_draws=count, evaluated_draws=len(rows), unevaluated_draws=remaining,
        noise_seed=seed, noise_domain=NOISE_DOMAIN, floor_mass=proposal['floor_mass'], guide_scale=1.,
        selected_count=len(known), rejected_count=sum(row['selected_at_all_original_anchors'] is False for row in rows),
        unknown_count=sum(row['selected_at_all_original_anchors'] is None for row in rows),
        weighted_selection={'log_known_estimate': average(known), 'log_unknown_upper_estimate': average(unknown),
            'log_known_plus_unknown_upper_estimate': average(known+unknown),
            'denominator': count, 'unattempted_draws': remaining,
            'unattempted_upper_rule': 'Each undrawn weighted contribution is at most 1/alpha; this is a completion envelope for the finite estimator, not a confidence bound.',
            'zero_log_sum_encoding': 'None means an empty observed contribution sum, never a proof of a zero physical probability.',
            'estimate_rule': 'sum(exp(log_weight)*indicator)/declared_N; never K/N or normalization by sum(weights), and never clamped to one.'},
        numerical_error=_moments(rows, count, complete), rows=rows, rng_kind='numpy.random.PCG64', numpy_version=np.__version__,
        algorithm_source_sha256={'tools/'+Path(__file__).name: W.sha(__file__)},
        new_native=0, new_scores=0, new_noise=new_draws, restored_draws=restored, scope=SCOPE)
    return value


def evaluate(context, *, output, count, seed, floor_mass, guide_scale=1., batch_size=32, stop=None):
    """Explicitly draw/weight the old selector, resuming completed draw checkpoints.

    Each NPZ contains analog union volts, exact codes and JSON metadata/RNG states.
    selection.json is written only after all declared draws (or an unavailable
    complete population); a stage-boundary stop writes progress.json instead.
    """
    root = context.root; output = Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output != root/'.local' and
        type(count) is int and count > 0 and type(seed) is int and 0 <= seed < 2**64 and
        type(batch_size) is int and batch_size > 0, 'Use a new local root, declared positive N/batch size and uint64 noise seed.')
    proposal = proposal_description(context, floor_mass=floor_mass, guide_scale=guide_scale)
    declaration = {'kind': DECLARATION_KIND, 'common_target': context.contract,
        'common_target_sha256': context.target_sha256, 'proposal': proposal, 'count': count, 'seed': seed,
        'batch_size': batch_size, 'noise_domain': NOISE_DOMAIN, 'rng_kind': 'numpy.random.PCG64',
        'numpy_version': np.__version__,
        'algorithm_source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__)}}
    output.mkdir(parents=True, exist_ok=True); plan = output/'plan.json'; _new_json(plan, declaration)
    final = output/'selection.json'
    if final.exists():
        value = W.read(final)
        W.require(value['plan'] == _binding(root, plan), 'The completed weighted selection belongs to another declaration.')
        return value
    if not context.available:
        value = _summary(context, [], count=count, seed=seed, proposal=proposal, complete=False, new_draws=0, restored=0)
        value.update(status='unknown_complete_joint_factor', unknown_count=count,
            unavailable_complete_population_draws=count, weighted_selection={
            'log_known_estimate': None, 'log_unknown_upper_estimate': None, 'log_known_plus_unknown_upper_estimate': None,
            'physical_probability_bounds': [0., 1.], 'reason': 'Complete population mean/observation unavailable; no proposal draw or zero substitution.'},
            plan=_binding(root, plan))
        _new_json(final, value); return value
    guide = np.asarray(context.observation['codes'], dtype=float)*joint_module.digital._LSB_V
    sigma = proposal['noise_sigma_V']; delta = (guide-context.mean)/sigma
    W.require(np.isfinite(delta).all(), 'The translated Gaussian guidance must remain finite in original volts/sigma units.')
    half_delta2 = .5*float(np.sum(delta*delta))
    normalizer = int(delta.size)*math.log(sigma*math.sqrt(2.*math.pi))
    choice = np.random.Generator(np.random.PCG64([seed, 0, NOISE_DOMAIN]))
    streams = [np.random.Generator(np.random.PCG64([seed, cid, NOISE_DOMAIN])) for cid in joint_module.digital.CONTACT_IDS]
    rows = []; new_draws = restored = 0
    for ordinal in range(count):
        checkpoint = output/f'draw-{ordinal:08d}.npz'
        if checkpoint.exists():
            with np.load(checkpoint, allow_pickle=False) as saved:
                metadata = json.loads(saved['metadata_utf8'].tobytes())
                W.require(metadata['plan'] == _binding(root, plan) and metadata['row']['draw_ordinal'] == ordinal and
                    joint_module._codes_sha(saved['codes']) == metadata['row']['union_adc_codes_sha256'],
                    'A saved weighted-noise draw changed identity/codes; never redraw it.')
            choice.bit_generator.state = metadata['choice_rng_after']
            for rng, state in zip(streams, metadata['contact_rng_after'], strict=True):rng.bit_generator.state = state
            row = metadata['row']; row['draw'] = _binding(root, checkpoint); rows.append(row); restored += 1
            continue
        marker = output/'STOP.json'
        if marker.exists():
            W.require(W.read(marker)['plan'] == _binding(root, plan), 'A different declaration owns this stop marker.')
        if _stopped(stop) or marker.exists():break
        guided = float(choice.random()) >= floor_mass
        raw = np.stack([rng.normal(0., sigma, context.mean.shape[1]) for rng in streams])
        analog = (guide if guided else context.mean)+raw
        z = (analog-context.mean)/sigma
        log_g_over_p = float(np.sum(delta*z))-half_delta2
        log_weight = -float(np.logaddexp(math.log(floor_mass), math.log1p(-floor_mass)+log_g_over_p))
        logp = -.5*float(np.sum(z*z))-normalizer
        zg = (analog-guide)/sigma; logg = -.5*float(np.sum(zg*zg))-normalizer
        logq = float(np.logaddexp(math.log(floor_mass)+logp, math.log1p(-floor_mass)+logg))
        W.require(all(math.isfinite(value) for value in (logp, logg, logq, log_weight)) and
            log_weight <= proposal['log_weight_upper_bound']+1e-12,
            'Resolve the full global Gaussian mixture density without clipping an invalid/underflowed weight.')
        codes = joint_module.digital._digitize(analog)[0].astype('<i2')
        events, flags = [], []
        for window, selector in context.selectors:
            event = window['event']; decision = selector.evaluate(codes[:, window['union_columns']])
            flag = joint_module.anchor_event(decision, event['anchor_index']); flags.append(flag)
            events.append({'original_trigger_id': event['original_trigger_id'], 'anchor_index': event['anchor_index'],
                'selected_at_original_anchor': flag, 'selection': decision})
        flag = False if any(value is False for value in flags) else None if any(value is None for value in flags) else True
        row = {'draw_ordinal': ordinal, 'proposal_component': 'observed_gaussian' if guided else 'original_gaussian',
            'log_target_noise_density': logp, 'log_guide_noise_density': logg, 'log_proposal_noise_density': logq,
            'log_guide_over_target_density': log_g_over_p, 'log_weight': log_weight,
            'union_adc_codes_sha256': joint_module._codes_sha(codes),
            'selected_at_all_original_anchors': flag, 'events': events}
        metadata = {'plan': _binding(root, plan), 'row': row,
            'choice_rng_after': deepcopy(choice.bit_generator.state),
            'contact_rng_after': [deepcopy(rng.bit_generator.state) for rng in streams]}
        with checkpoint.open('xb') as target:
            np.savez_compressed(target, analog_volts=np.asarray(analog, dtype='<f8'),
                codes=codes, metadata_utf8=np.frombuffer(W.encoded(metadata), dtype=np.uint8))
        row['draw'] = _binding(root, checkpoint); rows.append(row); new_draws += 1
        progress = _summary(context, rows, count=count, seed=seed, proposal=proposal, complete=False, new_draws=new_draws, restored=restored)
        progress['plan'] = _binding(root, plan); W.write(output/'progress.json', progress)
    complete = len(rows) == count
    value = _summary(context, rows, count=count, seed=seed, proposal=proposal, complete=complete, new_draws=new_draws, restored=restored)
    value['plan'] = _binding(root, plan)
    if complete:_new_json(final, value)
    else:W.write(output/'progress.json', value)
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stop', action='store_true'); parser.add_argument('--resume', action='store_true')
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    W.require(output.is_relative_to(root/'.local'), 'Use a project-local output root.')
    if args.stop:
        _new_json(output/'STOP.json', {'kind': KIND+'_stop', 'plan': _binding(root, output/'plan.json')})
        return
    if args.resume and (output/'STOP.json').exists():
        W.require(W.read(output/'STOP.json')['plan'] == _binding(root, output/'plan.json'), 'Resume only the matching noise declaration.')
        (output/'STOP.json').unlink()
    declaration = W.read(args.declaration)
    W.require(declaration['kind'] == DECLARATION_KIND, 'Declare the unchanged given-population union target and a new noise-IS stream.')
    observation = joint_module.load_observations(root, declaration['archive'], declaration['selected_original_trigger_ids'],
        electronic_initial_state=declaration['electronic_initial_state'])
    if 'observation' in declaration:
        W.require(observation['identity'] == joint_module._read(root, declaration['observation']), 'Keep the exact original union observation.')
    with np.load(joint_module._bound(root, declaration['mean']), allow_pickle=False) as saved:
        mean = saved['mean_V'] if 'mean_V' in saved else None
        W.require(np.array_equal(saved['absolute_sample_times_ns'], observation['absolute_sample_times_ns']),
            'Reuse the exact saved population-mean union clock.')
    context = joint_module.JointPopulationADC(root, observation, declaration['population_response'], mean,
        electronic_initial_state=declaration['electronic_initial_state'])
    result = evaluate(context, output=output, count=declaration['count'], seed=declaration['seed'],
        floor_mass=declaration['floor_mass'], guide_scale=declaration.get('guide_scale', 1.),
        batch_size=declaration.get('batch_size', 32))
    print(json.dumps({key: result[key] for key in ('kind','status','declared_draws','evaluated_draws','weighted_selection')}, allow_nan=False))


if __name__ == '__main__':main()
