"""Explicit resumable projected-Gaussian noise on saved complete populations.

Only a newly declared noise stream is sampled. Original populations, native
means, outer weights, ADC likelihoods and successful observed-cell admission
are reused. For each population S=L(Y)+mean_M[(p/q)1(A and codes!=Y)].
The full34-channel selector/card is unchanged; one global proposal label and
full Gaussian noise vector are used per draw. No component product or U-statistic.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import signal
import threading

import numpy as np

import gegi_population_observed_cell as observed
import gegi_population_projected_noise as projected
import gegi_population_selection_importance as noise

refinement = observed.refinement
activity = observed.activity
integral = observed.integral
joint = observed.joint
W = observed.W
KIND = 'gegi_saved_population_projected_noise_v1'
PLAN_KIND = KIND+'_plan'
ROW_KIND = KIND+'_row'
NOISE_DOMAIN = 0x50524A4E
IDENTITY = tuple(key for key in activity.INHERITED if key != 'noise_draws_per_population')
SCOPE = ('New explicitly declared full-support face-sum-projected Gaussian noise importance '
    'proposal on every original complete population. The physical Gaussian target, original '
    'ADC union, fixed covariates, full34-channel selector, original IDs/unknowns, native means, '
    'outer weights and exact numerator remain. Add saved exact observed-cell mass once and '
    'integrate only its outside-cell remainder with original declared M; outer paired covariance '
    'uses the original independent populations. No clamp/self-normalization, adaptive count/seed, '
    'component factorization, variance-improvement, convergence, source accuracy or coverage claim.')


def _sources():
    modules = (observed, projected, noise, refinement, activity, integral)
    return {**joint._sources(), **{'tools/'+Path(module.__file__).name: W.sha(module.__file__) for module in modules},
        'tools/'+Path(__file__).name: W.sha(__file__),
        'tools/gegi_pulse_stream.py': W.sha(projected.pulse.__file__),
        'tools/gegi_exposure_stream.py': W.sha(Path(joint.__file__).with_name('gegi_exposure_stream.py'))}


def _source(root, source_binding, observed_binding, read, bound):
    saved = read(observed_binding)
    W.require(saved['kind'] == observed.KIND and saved['status'] == 'numerically_unresolved_observed_cell_selection' and
        saved['source_refinement'] == source_binding and
        saved['observed_cell_admission']['status'] == 'supported_observed_cell_subset' and
        saved['observed_cell_admission']['observed_union_selected_at_all_original_anchors'] is True,
        'Bind the original complete refinement and its successful exact observed-cell admission.')
    source, observation, _, _, runtime = observed._inputs(root, read(saved['declaration']), read, bound)
    W.require(saved['numerator'] == source['numerator'] and
        saved['observed_cell_admission']['source_sha256'] == runtime and
        saved['observed_cell_admission']['union_adc_codes_sha256'] == observation['identity']['union_adc_codes_sha256'],
        'Reuse the same sealed original numerator and selector admission; never rerun admission.')
    return source, observation, saved


def prepare(root, output, *, source_refinement, observed_cell, count, floor_mass, noise_seeds, batch_size):
    """Save explicit configuration only; no projected mean, draw or selector runs."""
    root, output = Path(root).resolve(), Path(output).resolve()
    W.require(output.is_relative_to(root/'.local') and output != root/'.local' and
        (not output.exists() or not any(output.iterdir())), 'Use a new local output root; preserve all old science.')
    W.require(type(count) is int and count > 0 and type(batch_size) is int and batch_size > 0,
        'Explicitly declare a positive noise count and checkpoint-progress batch size.')
    alpha = projected._floor(floor_mass); read, bound, bindings = refinement._reader(root)
    source, _, saved = _source(root, source_refinement, observed_cell, read, bound)
    ids = [row['id'] for row in source['rows']]
    old_seeds = {row[key] for row in source['rows'] for key in ('population_seed', 'noise_seed', 'new_noise_seed')}
    W.require(type(noise_seeds) is dict and set(noise_seeds) == set(ids) and
        all(type(seed) is int and 0 <= seed < 2**64 for seed in noise_seeds.values()) and
        len(set(noise_seeds.values())) == len(ids) and not old_seeds.intersection(noise_seeds.values()),
        'Declare one distinct new uint64 noise seed for every original population; do not reuse old streams.')
    plan = {'kind': PLAN_KIND, **{key: deepcopy(source[key]) for key in IDENTITY},
        'source_refinement': deepcopy(source_refinement), 'source_plan': deepcopy(source['plan']),
        'observed_cell': deepcopy(observed_cell), 'observed_cell_admission': deepcopy(saved['observed_cell_admission']),
        'source_noise_draws_per_population': source['noise_draws_per_population'],
        'noise_draws_per_population': count, 'floor_mass': alpha, 'batch_size': batch_size,
        'noise_proposal_kind': projected.PROPOSAL_KIND, 'noise_domain': NOISE_DOMAIN,
        'rng_kind': 'numpy.random.PCG64', 'numpy_version': np.__version__,
        'rows': [{'id': row['id'], 'noise_seed': noise_seeds[row['id']], 'source_row': deepcopy(row)} for row in source['rows']],
        'source_sha256': _sources(), 'input_bindings': list(bindings.values()),
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0,
        'new_numerator_scores': 0, 'new_selector_evaluations': 0, 'scope': SCOPE}
    noise._new_json(output/'plan.json', plan)
    return {'kind': PLAN_KIND, 'plan': refinement.binding(root, output/'plan.json'),
        'population_count': len(ids), 'declared_noise_slots': count*len(ids), 'new_science_during_prepare': 0}


def _checked(root, output):
    root, output = Path(root).resolve(), Path(output).resolve(); read, bound, _ = refinement._reader(root)
    item = refinement.binding(root, output/'plan.json'); plan = read(item)
    W.require(plan['kind'] == PLAN_KIND and plan['noise_proposal_kind'] == projected.PROPOSAL_KIND and
        plan['noise_domain'] == NOISE_DOMAIN and plan['numpy_version'] == np.__version__,
        'Resume only the same declared projected-noise algorithm and NumPy/RNG implementation.')
    for binding in plan['input_bindings']:
        bound(binding)
    for ref, digest in plan['source_sha256'].items():
        W.require(W.sha(root/ref) == digest, 'A frozen projected-noise producer changed: '+ref)
    return root, output, plan, item


def _rng_state(choice, streams):
    return {'choice': deepcopy(choice.bit_generator.state),
        'contacts': [deepcopy(rng.bit_generator.state) for rng in streams]}


def _row_summary(plan_binding, spec, context, proposal, rows, count, complete):
    source = spec['source_row']; logw = source['log_importance_weight']
    base = {'kind': ROW_KIND, 'plan': deepcopy(plan_binding), 'id': spec['id'],
        'source_row': deepcopy(source), 'noise_seed': spec['noise_seed'], 'declared_draws': count,
        'common_target': deepcopy(context.contract), 'common_target_sha256': context.target_sha256,
        'proposal': proposal, 'evaluated_draws': len(rows), 'rows': rows,
        'new_native': 0, 'new_numerator_scores': 0, 'new_scores': 0, 'new_anchor_admissions': 0,
        'new_selector_evaluations': sum(len(row['events']) for row in rows)}
    if not context.available:
        return {**base, 'status': 'unknown_complete_joint_factor', 'selected_count': 0, 'unknown_count': count,
            'outside_cell_weighted_noise': {'status': 'unavailable_complete_native_response', 'selection_probability_bounds': [0., 1.]},
            'log_weighted_selection': None, 'log_unknown_selection_upper': logw,
            'weighted_noise_numerical_error': {'status': 'unavailable_complete_native_response',
                'log_known_mean_variance': None, 'log_known_mean_mcse': None}}
    known = [row['log_weight'] for row in rows if not row['same_observed_cell'] and row['selected_at_all_original_anchors'] is True]
    upper = [row['log_weight'] for row in rows if not row['same_observed_cell'] and row['selected_at_all_original_anchors'] is None]
    remaining = count-len(rows)
    if remaining:
        upper.append(math.log(remaining)-math.log(proposal['floor_mass']))
    outside = integral._mean(known, upper, count, [])
    remainder = None if outside['log_known_estimate'] is None else logw+outside['log_known_estimate']
    values = [row['log_weight'] if not row['same_observed_cell'] and row['selected_at_all_original_anchors'] is True else None for row in rows]
    return {**base, 'status': 'completed_projected_noise_selection' if complete else 'stopped_with_saved_noise_draws',
        'selected_count': sum(row['selected_at_all_original_anchors'] is True for row in rows),
        'unknown_count': sum(row['selected_at_all_original_anchors'] is None for row in rows)+remaining,
        'same_cell_draw_count': sum(row['same_observed_cell'] for row in rows),
        'outside_selected_count': len(known), 'outside_cell_weighted_noise': outside,
        'log_weighted_selection': integral._logsum([source['log_weighted_numerator'], remainder]),
        'log_unknown_selection_upper': None if outside['log_unknown_upper_estimate'] is None else logw+outside['log_unknown_upper_estimate'],
        'weighted_noise_numerical_error': refinement._moments(values, count) if complete else
            {'status': 'unavailable_incomplete_noise_rows', 'log_known_mean_variance': None, 'log_known_mean_mcse': None},
        'exact_cell_rule': 'Reuse original L(Y) once, without division by M. All newly drawn outside-cell weighted indicators retain the full declared M denominator.'}


def _run_row(root, folder, plan, plan_binding, spec, observation, *, stopped):
    final = folder/'selection.json'
    if final.is_file():
        saved = W.read(final)
        W.require(saved['kind'] == ROW_KIND and saved['plan'] == plan_binding and saved['id'] == spec['id'] and
            saved['noise_seed'] == spec['noise_seed'] and saved['declared_draws'] == plan['noise_draws_per_population'] and
            saved['status'] in ('completed_projected_noise_selection', 'unknown_complete_joint_factor'),
            'Keep the completed projected row; do not rerun its draws or selector.')
        return saved
    folder.mkdir(parents=True, exist_ok=True); source = spec['source_row']
    with np.load(joint._bound(root, source['mean']), allow_pickle=False) as archive:
        W.require(np.array_equal(archive['absolute_sample_times_ns'], observation['absolute_sample_times_ns']),
            'Keep the original complete population mean clock.')
        mean = np.asarray(archive['mean_V'], dtype=float) if 'mean_V' in archive else None
    context = joint.JointPopulationADC(root, observation, source['response'], mean,
        electronic_initial_state=plan['electronic_initial_state'])
    numerator = joint._read(root, source['numerator'])
    W.require(context.contract == numerator['common_target'] and context.target_sha256 == source['response_specific_common_target_sha256'],
        'The projected proposal must retain the exact old response-specific target and numerator.')
    proposal = projected.proposal_description(context, floor_mass=plan['floor_mass'],
        observation_binding=plan['observation'], mean_binding=source['mean'])
    count = plan['noise_draws_per_population']; rows = []
    if not context.available:
        result = _row_summary(plan_binding, spec, context, proposal, rows, count, True)
        noise._new_json(final, result); return result
    W.require(proposal['executable'] and proposal['status'] == 'available_projected_guidance',
        'An unavailable native response cannot supply a projected proposal.')
    guide = projected.projected_mean(mean, observation['codes'], adc_lsb_V=context.contract['adc_lsb_V'])
    choice = np.random.Generator(np.random.PCG64([spec['noise_seed'], 0, NOISE_DOMAIN]))
    streams = [np.random.Generator(np.random.PCG64([spec['noise_seed'], cid, NOISE_DOMAIN])) for cid in joint.digital.CONTACT_IDS]
    for ordinal in range(count):
        checkpoint = folder/f'draw-{ordinal:08d}.npz'
        if checkpoint.is_file():
            with np.load(checkpoint, allow_pickle=False) as archive:
                metadata = json.loads(archive['metadata_utf8'].tobytes())
                W.require(metadata['plan'] == plan_binding and metadata['population_id'] == spec['id'] and
                    metadata['rng_before'] == _rng_state(choice, streams) and
                    metadata['row']['draw_ordinal'] == ordinal and
                    metadata['row']['density']['proposal_kind'] == projected.PROPOSAL_KIND and
                    joint._codes_sha(archive['codes']) == metadata['row']['union_adc_codes_sha256'],
                    'A completed checkpoint changed identity/codes/RNG state; never redraw or reselect it.')
            choice.bit_generator.state = metadata['rng_after']['choice']
            for rng, state in zip(streams, metadata['rng_after']['contacts'], strict=True):
                rng.bit_generator.state = state
            row = metadata['row']; row['draw'] = refinement.binding(root, checkpoint); rows.append(row)
            continue
        if stopped():
            break
        before = _rng_state(choice, streams); uniform = float(choice.random()); guided = uniform >= plan['floor_mass']
        raw = np.stack([rng.normal(0., proposal['noise_sigma_V'], mean.shape[1]) for rng in streams])
        analog = (guide if guided else mean)+raw
        density = projected.log_density_ratio(analog, mean, guide,
            noise_sigma_V=proposal['noise_sigma_V'], floor_mass=plan['floor_mass'])
        codes = joint.digital._digitize(analog)[0].astype('<i2'); events, flags = [], []
        for window, selector in context.selectors:
            event = window['event']; decision = selector.evaluate(codes[:, window['union_columns']])
            flag = joint.anchor_event(decision, event['anchor_index']); flags.append(flag)
            events.append({'original_trigger_id': event['original_trigger_id'], 'anchor_index': event['anchor_index'],
                'selected_at_original_anchor': flag, 'selection': decision})
        flag = False if any(value is False for value in flags) else None if any(value is None for value in flags) else True
        same = bool(np.array_equal(codes, observation['codes']))
        W.require(not same or flag is True, 'Identical observed codes disagree with the saved unchanged-selector admission.')
        row = {'draw_ordinal': ordinal, 'proposal_component': 'face_sum_projected_gaussian' if guided else 'original_gaussian',
            'mixture_uniform': uniform, 'density': density, 'log_weight': density['log_weight'],
            'union_adc_codes_sha256': joint._codes_sha(codes), 'same_observed_cell': same,
            'selected_at_all_original_anchors': flag, 'events': events}
        metadata = {'plan': deepcopy(plan_binding), 'population_id': spec['id'], 'row': row,
            'rng_before': before, 'rng_after': _rng_state(choice, streams)}
        with checkpoint.open('xb') as target:
            np.savez_compressed(target, analog_volts=np.asarray(analog, dtype='<f8'), codes=codes,
                metadata_utf8=np.frombuffer(W.encoded(metadata), dtype=np.uint8))
        row['draw'] = refinement.binding(root, checkpoint); rows.append(row)
        if len(rows) % plan['batch_size'] == 0:
            W.write(folder/'progress.json', _row_summary(plan_binding, spec, context, proposal, rows, count, False))
    complete = len(rows) == count
    result = _row_summary(plan_binding, spec, context, proposal, rows, count, complete)
    if complete:
        noise._new_json(final, result)
    else:
        W.write(folder/'progress.json', result)
    return result


def _aggregate(root, output, plan, plan_binding, source):
    rows = []; inputs = list(plan['input_bindings']); unknown_ids = []; selector_calls = 0
    for spec in plan['rows']:
        item = refinement.binding(root, output/spec['id']/'selection.json'); saved = W.read(root/item['ref']); original = spec['source_row']
        W.require(saved['kind'] == ROW_KIND and saved['plan'] == plan_binding and saved['id'] == spec['id'] and
            saved['status'] in ('completed_projected_noise_selection', 'unknown_complete_joint_factor'),
            'Aggregate only completed original population slots, including explicit native unknowns.')
        identity = ('id', 'population_seed', 'sample', 'weight', 'population_roster', 'response', 'mean', 'numerator',
            'log_importance_weight', 'log_weighted_numerator', 'log_unknown_numerator_upper', 'response_specific_common_target_sha256')
        row = {key: deepcopy(original[key]) for key in identity}
        row.update(new_selection=item, new_noise_seed=spec['noise_seed'],
            log_weighted_selection=saved['log_weighted_selection'], log_unknown_selection_upper=saved['log_unknown_selection_upper'],
            new_noise_draws_evaluated=saved['evaluated_draws'], selected_draws=saved['selected_count'], unknown_draws=saved['unknown_count'],
            weighted_noise_numerical_error=deepcopy(saved['weighted_noise_numerical_error']))
        if row['log_unknown_selection_upper'] is not None:
            unknown_ids.append(row['id'])
        rows.append(row); inputs.append(item); selector_calls += saved['new_selector_evaluations']
    numerator = deepcopy(source['numerator'])
    selection = integral._mean([row['log_weighted_selection'] for row in rows],
        [row['log_unknown_selection_upper'] for row in rows], plan['population_count'], unknown_ids)
    unknown = bool(numerator['unknown_population_ids'] or unknown_ids)
    return {'kind': KIND, 'status': 'numerically_unresolved_projected_noise_selection',
        'formal_target_status': 'unavailable_unknown_contributions' if unknown else 'numerically_unresolved',
        **{key: deepcopy(plan[key]) for key in IDENTITY}, 'plan': deepcopy(plan_binding),
        'source_refinement': deepcopy(plan['source_refinement']), 'source_plan': deepcopy(plan['source_plan']),
        'observed_cell': deepcopy(plan['observed_cell']), 'observed_cell_admission': deepcopy(plan['observed_cell_admission']),
        'noise_draws_per_population': plan['noise_draws_per_population'], 'floor_mass': plan['floor_mass'],
        'noise_proposal_kind': projected.PROPOSAL_KIND, 'numerator': numerator, 'selection': selection,
        'conditional_diagnostic': activity._ratio(numerator, selection),
        'numerical_error': refinement._paired(rows, numerator['log_known_estimate'], selection['log_known_estimate'], unknown),
        'rows': rows, 'concentration': {'numerator': activity._concentration([row['log_weighted_numerator'] for row in rows],
            plan['population_count'], numerator['unknown_population_ids']),
            'selection': activity._concentration([row['log_weighted_selection'] for row in rows], plan['population_count'], unknown_ids)},
        'input_bindings': inputs, 'source_sha256': deepcopy(plan['source_sha256']),
        'evaluated_noise_draws': sum(row['new_noise_draws_evaluated'] for row in rows),
        'new_noise': sum(row['new_noise_draws_evaluated'] for row in rows),
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_numerator_scores': 0,
        'new_scores': 0, 'new_selector_evaluations': selector_calls,
        'new_anchor_admissions': 0, 'old_noise_draws_reweighted': 0, 'scope': SCOPE}


def run(root, output, *, stop=None, resume=False):
    """Stop at draw boundaries; completed checkpoints restore without any redraw."""
    root, output, plan, item = _checked(root, output)
    if (output/'COMPLETE.json').is_file():
        saved = W.read(output/'COMPLETE.json')
        W.require(saved['plan'] == item and saved['kind'] == KIND+'_completion', 'Keep the completed declared run.')
        joint._bound(root, saved['result']); return saved
    marker = output/'STOP.json'
    if marker.is_file():
        W.require(W.read(marker)['plan'] == item, 'A different plan owns the stop marker.')
        if resume:
            marker.unlink()
    stopped = lambda: noise._stopped(stop) or marker.is_file()
    read, bound, _ = refinement._reader(root)
    source, observation, _ = _source(root, plan['source_refinement'], plan['observed_cell'], read, bound)
    W.require([spec['source_row'] for spec in plan['rows']] == source['rows'], 'Retain every original population and numerator in order.')
    completed = []
    for spec in plan['rows']:
        if stopped():
            break
        row = _run_row(root, output/spec['id'], plan, item, spec, observation, stopped=stopped)
        if row['status'] == 'stopped_with_saved_noise_draws':
            break
        completed.append({'id': spec['id'], 'selection': refinement.binding(root, output/spec['id']/'selection.json')})
        W.write(output/'progress.json', {'kind': KIND, 'plan': item, 'completed_rows': completed})
    if len(completed) != len(plan['rows']):
        return {'kind': KIND, 'status': 'stopped_with_saved_noise_checkpoints', 'plan': item,
            'completed_population_rows': completed, 'new_population_draws': 0, 'new_native': 0, 'new_numerator_scores': 0}
    result = _aggregate(root, output, plan, item, source); noise._new_json(output/'result.json', result)
    receipt = {'kind': KIND+'_completion', 'status': 'completed_declared_projected_noise_selection', 'plan': item,
        'result': refinement.binding(root, output/'result.json'), 'rows': completed, 'new_noise': result['new_noise'],
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_numerator_scores': 0,
        'new_scores': 0, 'new_selector_evaluations': result['new_selector_evaluations'], 'new_anchor_admissions': 0}
    noise._new_json(output/'COMPLETE.json', receipt); return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run', 'stop'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-refinement-ref'); parser.add_argument('--source-refinement-sha256')
    parser.add_argument('--observed-cell-ref'); parser.add_argument('--observed-cell-sha256')
    parser.add_argument('--count', type=int); parser.add_argument('--floor-mass', type=float)
    parser.add_argument('--noise-seed', action='append', default=[], metavar='POPULATION_ID=UINT64')
    parser.add_argument('--batch-size', type=int); parser.add_argument('--resume', action='store_true')
    args = parser.parse_args(); root, output = args.root.resolve(), args.output.resolve()
    if args.stage == 'prepare':
        W.require(all((args.source_refinement_ref, args.source_refinement_sha256, args.observed_cell_ref, args.observed_cell_sha256)),
            'Bind the old complete refinement and successful observed-cell result explicitly.')
        seeds = {}
        for value in args.noise_seed:
            name, seed = value.split('=', 1); W.require(name not in seeds, 'Declare each population seed once.'); seeds[name] = int(seed)
        result = prepare(root, output,
            source_refinement={'ref': args.source_refinement_ref, 'sha256': args.source_refinement_sha256},
            observed_cell={'ref': args.observed_cell_ref, 'sha256': args.observed_cell_sha256}, count=args.count,
            floor_mass=args.floor_mass, noise_seeds=seeds, batch_size=args.batch_size)
    elif args.stage == 'stop':
        plan = W.read(output/'plan.json'); W.require(plan['kind'] == PLAN_KIND, 'Stop only this projected-noise plan.')
        result = {'kind': KIND+'_stop', 'plan': refinement.binding(root, output/'plan.json')}
        noise._new_json(output/'STOP.json', result)
    else:
        stopped = threading.Event(); previous = signal.signal(signal.SIGINT, lambda *_: stopped.set())
        try:
            result = run(root, output, stop=stopped, resume=args.resume)
        finally:
            signal.signal(signal.SIGINT, previous)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
