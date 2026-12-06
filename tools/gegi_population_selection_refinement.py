"""New weighted-noise selection on complete, immutable saved populations.

Only the conditional noise proposal changes. Original population draws, native
responses, ADC numerators, outer weights and their denominator remain intact.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import signal
import sys
import threading

import gegi_population_importance_integral as integral

W = integral.W
KIND = 'gegi_saved_population_selection_refinement_v1'
PLAN_KIND = KIND + '_plan'
OLD_COMPLETE = 'gegi_population_importance_integral_completion_v1'
OLD_ROW = 'gegi_population_importance_integral_row_completion_v1'
SOURCES = ('gegi_population_selection_refinement.py', 'gegi_population_selection_importance.py',
           'gegi_population_importance_integral.py',
           'gegi_population_joint_adc.py', 'gegi_adc_measurement_kernel.py', 'gegi_digital_readout.py',
           'gegi_conditional_adc_selector.py', 'gegi_full_context_selection_mass.py')


def binding(root, path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(root), 'Keep refinement inputs and outputs inside this project.')
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _reader(root):
    bindings = {}
    def bound(item):
        W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact ref/SHA256 bindings.')
        path = W.safe_path(root, item['ref'])
        W.require(path.is_file() and W.sha(path) == item['sha256'], 'A saved input changed: ' + item['ref'])
        W.require(item['ref'] not in bindings or bindings[item['ref']] == item, 'A saved binding has conflicting hashes.')
        bindings[item['ref']] = deepcopy(item)
        return path
    return lambda item: W.read(bound(item)), bound, bindings


def _save(path, value):
    body = W.encoded(value) + b'\n'
    if path.exists():
        W.require(path.read_bytes() == body, 'Preserve the existing refinement output: ' + str(path))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(body)


def _source(root, completion_binding):
    """Read the actual PR86 completion schema, never run its old producer."""
    read, bound, bindings = _reader(root)
    complete = read(completion_binding)
    W.require(complete['kind'] == OLD_COMPLETE and complete['status'] == 'completed_declared_four_population_integral',
              'Bind the completed original population integral, not a pending/new roster.')
    execution, declaration, result = (read(complete[key]) for key in ('execution', 'declaration', 'result'))
    proposal = read(declaration['proposal']); observation = read(execution['observation'])
    n = execution['population_count']; specs = execution['rows']; entries = declaration['rows']
    W.require(execution['kind'] == integral.EXECUTION_KIND and declaration['kind'] == integral.DECLARATION_KIND and
        result['kind'] == integral.KIND and declaration['execution'] == complete['execution'] == result['execution'] and
        result['declaration'] == complete['declaration'] and proposal['kind'] == integral.PROPOSAL_KIND and
        declaration['proposal'] == execution['proposal'] == result['proposal'] and
        execution['target_population'] == proposal['target_population'] == result['target_population'] and
        execution['observation'] == proposal['observation'] == result['observation'] and
        execution['archive'] == observation['archive'] == result['archive'] and
        execution['selected_original_trigger_ids'] == proposal['selected_original_trigger_ids'] ==
            observation['selected_original_trigger_ids'] == result['selected_original_trigger_ids'] and
        execution['electronic_initial_state'] == observation['electronic_initial_state'] == result['electronic_initial_state'] and
        type(n) is int and n > 0 and n == complete['population_count'] == result['population_count'] ==
            len(specs) == len(entries) == len(complete['rows']) == len(result['rows']),
        'Keep every original population and its exact physical target, ADC union, quiet clock and integration declaration.')
    rows = []; ids = [row['id'] for row in specs]
    W.require(ids == [row['id'] for row in entries] == [row['id'] for row in result['rows']] and len(set(ids)) == n,
              'Retain the complete original population order; no accepted-subset reuse.')
    for spec, entry, saved, row_binding in zip(specs, entries, result['rows'], complete['rows'], strict=True):
        row = read(row_binding)
        W.require(row['kind'] == OLD_ROW and row['id'] == spec['id'] == entry['id'] == saved['id'] and
            row['execution'] == complete['execution'] and row['proposal'] == declaration['proposal'] and
            row['target_population'] == execution['target_population'] and
            row_binding['ref'] == spec['completion_ref'] and
            all(row[key] == spec[key] == entry[key] == saved[key] for key in ('population_seed', 'noise_seed')),
            'Each original row completion must match its declared paths, streams and population identity.')
        for key in ('sample', 'weight', 'response', 'mean', 'numerator', 'selection'):
            bound(row[key])
            W.require(row[key]['ref'] == spec[key + '_ref'], 'A completed response/mean/factor changed its original path.')
        W.require(all(row[key] == entry[key] == saved[key] for key in ('weight', 'numerator', 'selection')),
                  'The saved integral must use the exact completed row factors and weights.')
        weight, numerator, old_selection, response = (read(row[key]) for key in ('weight', 'numerator', 'selection', 'response'))
        contract = numerator['common_target']; logw = weight['log_importance_weight']
        W.require(weight['kind'] == 'gegi_marked_population_importance_v1_weight' and
            weight['status'] == 'completed_unlabelled_palm_mixture_density_ratio' and
            weight['proposal'] == declaration['proposal'] and weight['target_population'] == execution['target_population'] and
            weight['population_roster'] == row['population_roster'] == response['identity']['population_roster'] and
            response['identity']['population_model'] == execution['target_population'] and
            integral._finite(logw) and logw == row['log_importance_weight'] == saved['log_importance_weight'] and
            logw <= -math.log(proposal['epsilon']) + 1e-12 and
            numerator['kind'] == integral.FACTOR_KIND + '_numerator' and
            numerator['measurement_kind'] == integral.MEASUREMENT_KIND and
            numerator['common_target'] == old_selection['common_target'] and
            numerator['common_target_sha256'] == old_selection['common_target_sha256'] == row['common_target_sha256'] == W.digest(contract) and
            contract['population_response'] == row['response'] and
            contract['population_response_identity_sha256'] == W.digest(response['identity']) and
            contract['observation'] == observation and contract['electronic_initial_state'] == execution['electronic_initial_state'] and
            integral._common(contract, execution['target_population'], execution['observation'], numerator['source_sha256']) == result['common_measure'],
            'Reuse the same whole population, complete response, quiet-clock operator and original ADC numerator.')
        known = numerator['status'] == 'completed_given_population_union_probability'
        W.require((known and integral._finite(numerator['log_probability']) and numerator['log_probability'] <= 0.) or
            (numerator['status'] == 'unknown_complete_joint_factor' and numerator['log_probability'] is None),
            'Preserve explicit known/unknown ADC factors without rescoring.')
        expected = logw + numerator['log_probability'] if known else None
        W.require(saved['log_weighted_numerator'] == expected and
            saved['log_unknown_numerator_upper'] == (None if known else logw),
            'The original weighted numerator and unknown upper contribution must remain unchanged.')
        rows.append({'id': row['id'], 'old_completion': deepcopy(row_binding),
            **{key: deepcopy(row[key]) for key in ('population_seed', 'noise_seed', 'sample', 'weight', 'population_roster',
                'response', 'mean', 'numerator', 'selection')},
            'response_specific_common_target_sha256': row['common_target_sha256'],
            'log_importance_weight': logw, 'log_weighted_numerator': saved['log_weighted_numerator'],
            'log_unknown_numerator_upper': saved['log_unknown_numerator_upper']})
    return complete, execution, result, rows, bindings


def prepare(root, output, old_completion, *, count, floor_mass, noise_seeds, guide_scale=1., batch_size=32):
    """Predeclare only new conditional-noise work on every saved population."""
    root, output = Path(root).resolve(), Path(output).resolve()
    W.require(output.is_relative_to(root / '.local') and output != root / '.local' and
        (not output.exists() or not any(output.iterdir())), 'Use a new local refinement directory; old science is immutable.')
    complete, execution, old_result, rows, bindings = _source(root, old_completion)
    W.require(type(count) is int and count > 0 and type(batch_size) is int and batch_size > 0 and
        integral._finite(floor_mass) and 0. < floor_mass < 1. and guide_scale == 1.,
        'Declare positive draw/batch counts, a positive prior Gaussian floor below one and the original noise scale.')
    old_seeds = {row[key] for row in rows for key in ('population_seed', 'noise_seed')}
    W.require(type(noise_seeds) in (list, tuple) and len(noise_seeds) == len(rows) and
        all(type(seed) is int and 0 <= seed < 2**64 for seed in noise_seeds) and
        len(set(noise_seeds)) == len(rows) and not set(noise_seeds).intersection(old_seeds),
        'Use one new distinct uint64 noise seed per original population; never reuse its population or old-noise stream.')
    for row, seed in zip(rows, noise_seeds, strict=True):
        row.update(new_noise_seed=seed, output_ref=(output / row['id']).relative_to(root).as_posix())
    plan = {'kind': PLAN_KIND, 'old_integral_completion': deepcopy(old_completion),
        'old_execution': deepcopy(complete['execution']), 'old_integral_declaration': deepcopy(complete['declaration']),
        'old_integral_result': deepcopy(complete['result']), 'proposal': deepcopy(execution['proposal']),
        'target_population': deepcopy(execution['target_population']), 'observation': deepcopy(execution['observation']),
        'archive': deepcopy(execution['archive']), 'selected_original_trigger_ids': execution['selected_original_trigger_ids'],
        'electronic_initial_state': deepcopy(execution['electronic_initial_state']), 'population_count': len(rows),
        'noise_proposal_kind': 'gaussian_floor_observed_union_shift_v1', 'floor_mass': floor_mass,
        'guide_scale': guide_scale, 'noise_draws_per_population': count, 'batch_size': batch_size,
        'rows': rows, 'input_bindings': list(bindings.values()), 'common_measure': deepcopy(old_result['common_measure']),
        'source_sha256': {'tools/' + name: W.sha(root / 'tools' / name) for name in SOURCES},
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_numerator_scores': 0,
        'scope': 'A new normalized noise importance proposal for the same quiet-start union selection target. Reuse all old outer populations, weights, responses, means and numerators. No physical target, population count or old noise is changed; no automatic count/seed extension.'}
    _save(output / 'plan.json', plan)
    return {'plan': binding(root, output / 'plan.json'), 'population_count': len(rows),
        'declared_new_noise_draws': count * len(rows), 'new_science_during_prepare': 0}


def _checked(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    plan = W.read(output / 'plan.json')
    W.require(plan['kind'] == PLAN_KIND, 'Use the predeclared saved-population selection refinement.')
    _, bound, _ = _reader(root)
    for item in plan['input_bindings']:
        bound(item)
    for ref, digest in plan['source_sha256'].items():
        W.require(W.sha(root / ref) == digest, 'A frozen refinement producer changed: ' + ref)
    return root, output, plan


def run(root, output, *, stop=None):
    """Resume new weighted selection only; callbacks/CTRL-C stop at draw boundaries."""
    root, output, plan = _checked(root, output)
    if (output / 'COMPLETE.json').is_file():
        prior = W.read(output / 'COMPLETE.json')
        _, bound, _ = _reader(root)
        W.require(prior['kind'] == KIND + '_completion' and prior['plan'] == binding(root, output / 'plan.json'),
                  'The completed refinement belongs to another plan.')
        bound(prior['result'])
        return prior
    import numpy as np
    import gegi_population_joint_adc as joint
    import gegi_population_selection_importance as noise
    read, bound, _ = _reader(root)
    requested = lambda: stop.is_set() if hasattr(stop, 'is_set') else bool(stop()) if callable(stop) else False
    observation = joint.load_observations(root, plan['archive'], plan['selected_original_trigger_ids'],
                                         electronic_initial_state=plan['electronic_initial_state'])
    W.require(observation['identity'] == read(plan['observation']), 'Keep the exact original ADC union and absolute clock.')
    completed = []
    for row in plan['rows']:
        if requested():
            break
        folder = root / row['output_ref']; folder.mkdir(parents=True, exist_ok=True)
        with np.load(bound(row['mean']), allow_pickle=False) as archive:
            W.require(np.array_equal(archive['absolute_sample_times_ns'], observation['absolute_sample_times_ns']),
                      'The saved complete mean and original union clock differ.')
            mean = np.asarray(archive['mean_V'], dtype=float) if 'mean_V' in archive else None
        context = joint.JointPopulationADC(root, observation, row['response'], mean,
                                          electronic_initial_state=plan['electronic_initial_state'])
        numerator = read(row['numerator'])
        W.require(context.contract == numerator['common_target'] and context.target_sha256 == row['response_specific_common_target_sha256'] and
            context._base()['source_sha256'] == numerator['source_sha256'],
            'The new noise proposal must retain the exact old response-specific selector/physical target.')
        result = noise.evaluate(context, output=folder, count=plan['noise_draws_per_population'], seed=row['new_noise_seed'],
            floor_mass=plan['floor_mass'], guide_scale=plan['guide_scale'], batch_size=plan['batch_size'], stop=stop)
        if not (folder / 'selection.json').is_file():
            break
        W.require(result['common_target'] == numerator['common_target'], 'New selection changed the original population target.')
        completed.append({'id': row['id'], 'selection': binding(root, folder / 'selection.json')})
        W.write(output / 'progress.json', {'kind': KIND, 'plan': binding(root, output / 'plan.json'), 'completed_rows': completed})
    if len(completed) != len(plan['rows']):
        return {'kind': KIND, 'status': 'stopped_with_saved_noise_checkpoints', 'completed_rows': len(completed),
                'new_population_draws': 0, 'new_native': 0, 'new_numerator_scores': 0}
    result = summarize(root, output)
    _save(output / 'result.json', result)
    receipt = {'kind': KIND + '_completion', 'status': 'completed_new_weighted_selection',
        'plan': binding(root, output / 'plan.json'), 'result': binding(root, output / 'result.json'), 'rows': completed,
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_numerator_scores': 0,
        'new_noise': result['evaluated_new_noise_draws']}
    _save(output / 'COMPLETE.json', receipt)
    return receipt


def _moments(log_values, count):
    """Stable ordinary sample-mean variance; absent known terms are zero."""
    positive = [value for value in log_values if value is not None]
    result = {'status': 'unavailable', 'log_known_mean_variance': None, 'log_known_mean_mcse': None,
        'scope': 'Empirical variance of weighted indicator draws divided by their original N, not a binomial variance. Zero empirical variance does not establish exact selection precision.'}
    if count < 2 or not positive:
        result['reason'] = 'At least two draws and a positive known weighted indicator are needed.'
        return result
    high = max(positive); values = [0. if value is None else math.exp(value - high) for value in log_values]
    average = math.fsum(values) / count
    variance = math.fsum((value - average)**2 for value in values) / (count * (count - 1))
    if variance <= 0.:
        result['reason'] = 'Zero empirical weighted variance is not exact noise precision.'
        return result
    log_variance = 2 * high + math.log(variance)
    result.update(status='available_known_part_weighted_sample_moment',
                  log_known_mean_variance=log_variance, log_known_mean_mcse=log_variance / 2)
    return result


def _paired(rows, log_numerator, log_selection, unknown):
    n = len(rows)
    result = {'status': 'unavailable', 'first_order_log_ratio_mcse': None,
        'empirical_first_order_log_ratio_mcse': None, 'population_count': n,
        'scope': 'Paired sample covariance of (old w*L,new w*weighted_selection) across the original independent populations, divided by n. New inner weighted-noise variation is already included and is not added twice. Neither inner draws nor selected counts are outer populations or binomial precision.'}
    if n < 2 or log_numerator is None or log_selection is None:
        result['reason'] = 'Positive known N/S and at least two original populations are required.'
        return result
    x = [0. if row['log_weighted_numerator'] is None else math.exp(row['log_weighted_numerator'] - log_numerator) for row in rows]
    y = [0. if row['log_weighted_selection'] is None else math.exp(row['log_weighted_selection'] - log_selection) for row in rows]
    mx, my = math.fsum(x) / n, math.fsum(y) / n
    xx = math.fsum((value - mx)**2 for value in x) / (n - 1)
    yy = math.fsum((value - my)**2 for value in y) / (n - 1)
    xy = math.fsum((a - mx)*(b - my) for a, b in zip(x, y)) / (n - 1)
    differences = [a - b for a, b in zip(x, y)]; md = math.fsum(differences) / n
    variance = math.fsum((value - md)**2 for value in differences) / (n * (n - 1))
    result.update(normalised_paired_sample_covariance=[[xx, xy], [xy, yy]],
        normalised_mean_covariance=[[xx / n, xy / n], [xy / n, yy / n]],
        empirical_first_order_log_ratio_mcse=math.sqrt(variance), log_ratio_delta_method_variance=variance)
    if unknown:
        result['reason'] = 'Full-target unknown contributions remain; the empirical covariance describes known parts only.'
    elif variance <= 0.:
        result['reason'] = 'Zero empirical paired variance with finite samples is not exact precision.'
    else:
        result.update(status='available_paired_first_order_finite_population_limitation', first_order_log_ratio_mcse=math.sqrt(variance))
    return result


def summarize(root, output):
    """Read new weighted selections; preserve the old numerator verbatim."""
    root, output, plan = _checked(root, output)
    read, bound, bindings = _reader(root)
    old = read(plan['old_integral_result']); n = plan['population_count']; m = plan['noise_draws_per_population']
    known, upper, unknown_s, rows = [], [], [], []
    for row in plan['rows']:
        item = binding(root, root / row['output_ref'] / 'selection.json'); selected = read(item)
        numerator = read(row['numerator'])
        W.require(selected['kind'] == 'gegi_population_union_noise_importance_selection_v1' and
            selected['measurement_kind'] == integral.MEASUREMENT_KIND and
            selected['common_target'] == numerator['common_target'] and
            selected['common_target_sha256'] == row['response_specific_common_target_sha256'] and
            selected['source_sha256'] == numerator['source_sha256'] and
            selected['algorithm_source_sha256'] == {'tools/gegi_population_selection_importance.py':
                plan['source_sha256']['tools/gegi_population_selection_importance.py']} and
            selected['selected_original_trigger_ids'] == plan['selected_original_trigger_ids'] and
            selected['declared_draws'] == m and selected['noise_seed'] == row['new_noise_seed'] and
            selected['floor_mass'] == plan['floor_mass'] and selected['guide_scale'] == plan['guide_scale'] and
            type(selected['evaluated_draws']) is int and 0 <= selected['evaluated_draws'] <= m and
            len(selected['rows']) == selected['evaluated_draws'],
            'New weighted selection must retain the exact old population/ADC target and all predeclared new noise slots.')
        noise_known, noise_unknown, values = [], [], []
        for ordinal, draw in enumerate(selected['rows']):
            logw = draw['log_weight']; flag = draw['selected_at_all_original_anchors']
            logp, logq = draw['log_target_noise_density'], draw['log_proposal_noise_density']
            W.require(draw['draw_ordinal'] == ordinal and (flag is True or flag is False or flag is None) and
                all(integral._finite(value) for value in (logw, logp, logq)) and
                logw <= -math.log(plan['floor_mass']) + 1e-10 and
                abs((logp - logq) - logw) <= 64 * sys.float_info.epsilon * max(1., abs(logp), abs(logq), abs(logw)) and
                [event['original_trigger_id'] for event in draw['events']] == plan['selected_original_trigger_ids'],
                'Every full-union noise draw needs its exact p/q weight and complete original-ID selector decisions.')
            bound(draw['draw'])
            if flag is True:
                noise_known.append(logw)
            if flag is None:
                noise_unknown.append(logw)
            values.append(logw if flag is True else None)
        unevaluated = m - len(values)
        unavailable = selected['status'] == 'unknown_complete_joint_factor'
        if unevaluated and not unavailable:
            noise_unknown.append(math.log(unevaluated) - math.log(plan['floor_mass']))
        summary = integral._mean(noise_known, noise_unknown, m, [])
        weighted = selected['weighted_selection']
        if unavailable:
            W.require(not values and weighted.get('physical_probability_bounds') == [0., 1.] and
                all(weighted[key] is None for key in ('log_known_estimate', 'log_unknown_upper_estimate',
                    'log_known_plus_unknown_upper_estimate')),
                'An unavailable complete response retains S in [0,1]; no fake proposal draws or zero means.')
        else:
            for key in ('log_known_estimate', 'log_unknown_upper_estimate', 'log_known_plus_unknown_upper_estimate'):
                a, b = summary[key], weighted[key]
                W.require(a is None and b is None or integral._finite(a) and integral._finite(b) and
                    math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-10),
                    'Weighted selection must use the original total draw count and all unknown completion upper terms.')
        logw = row['log_importance_weight']
        ls = None if weighted['log_known_estimate'] is None else logw + weighted['log_known_estimate']
        us = logw if unavailable else None if weighted['log_unknown_upper_estimate'] is None else logw + weighted['log_unknown_upper_estimate']
        if ls is not None:
            known.append(ls)
        if us is not None:
            upper.append(us); unknown_s.append(row['id'])
        moments = _moments(values, m) if not unevaluated else {'status': 'unavailable_incomplete_noise_rows',
            'log_known_mean_variance': None, 'log_known_mean_mcse': None}
        rows.append({**deepcopy(row), 'new_selection': item, 'log_weighted_selection': ls,
            'log_unknown_selection_upper': us, 'new_noise_draws_evaluated': len(values),
            'weighted_noise_numerical_error': moments,
            'unknown_selection_scope': 'complete response probability S in [0,1]' if unavailable else 'finite weighted-noise completion envelope',
            'selected_draws': sum(draw['selected_at_all_original_anchors'] is True for draw in selected['rows']),
            'unknown_draws': sum(draw['selected_at_all_original_anchors'] is None for draw in selected['rows']) + unevaluated})
    numerator = deepcopy(old['numerator'])
    selection = integral._mean(known, upper, n, unknown_s)
    ln, ls = numerator['log_known_estimate'], selection['log_known_estimate']
    un, us = numerator['log_known_plus_unknown_upper_estimate'], selection['log_known_plus_unknown_upper_estimate']
    unknown = bool(numerator['unknown_population_ids'] or unknown_s)
    ratio = {'status': 'known_part_ratio_available' if ln is not None and ls is not None else 'unavailable_nonpositive_known_estimate',
        'log_ratio_known_part': None if ln is None or ls is None else ln - ls,
        'log_unknown_envelope_lower': None if ln is None or us is None else ln - us,
        'log_unknown_envelope_upper': None if un is None or ls is None else un - ls,
        'lower_is_zero': ln is None and us is not None, 'upper_unbounded': ls is None,
        'unknown_contributions_present': unknown,
        'scope': 'Algebraic completion envelope of these finite ordinary-IS estimates; not confidence limits or physical coverage. Noise IS estimates are not clamped to one.'}
    return {'kind': KIND, 'status': 'numerically_unresolved_fixed_population_selection_refinement',
        'plan': binding(root, output / 'plan.json'), 'old_integral_completion': plan['old_integral_completion'],
        'old_integral_result': plan['old_integral_result'], 'old_integral_declaration': plan['old_integral_declaration'],
        **{key: deepcopy(plan[key]) for key in ('proposal', 'target_population', 'observation', 'archive',
            'selected_original_trigger_ids', 'electronic_initial_state', 'common_measure', 'population_count',
            'noise_draws_per_population', 'floor_mass', 'guide_scale')},
        'common_measure_sha256': old['common_measure_sha256'], 'source_families': deepcopy(old['source_families']),
        'maximum_outer_importance_weight': old['maximum_importance_weight'],
        'maximum_noise_importance_weight': 1. / plan['floor_mass'],
        'numerator': numerator, 'selection': selection, 'conditional_diagnostic': ratio,
        'numerical_error': _paired(rows, ln, ls, unknown), 'rows': rows,
        'input_bindings': list({item['ref']: item for item in [*plan['input_bindings'], *bindings.values(), binding(root, output / 'plan.json')]}.values()),
        'source_sha256': {'tools/' + Path(__file__).name: W.sha(__file__),
                          'tools/gegi_population_importance_integral.py': W.sha(integral.__file__)},
        'evaluated_new_noise_draws': sum(row['new_noise_draws_evaluated'] for row in rows),
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_numerator_scores': 0,
        'estimator': 'Nhat=original mean(w_outer*L); Shat=mean(w_outer*mean_newnoise(p_noise/q_noise*I_selection)); original outer n and inner M, never self-normalize.',
        'scope': 'Same finite-population quiet-start physical/ADC target; only new conditional noise proposal. All original populations, unknowns and numerator factors remain. Finite paired/weighted sample errors do not establish convergence, exact boundary precision, source accuracy, posterior or coverage.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare', 'run', 'aggregate'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--old-complete', type=Path)
    parser.add_argument('--count', type=int); parser.add_argument('--floor-mass', type=float)
    parser.add_argument('--noise-seed', type=int, action='append', default=[])
    parser.add_argument('--guide-scale', type=float, default=1.)
    parser.add_argument('--batch-size', type=int, default=32)
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    if args.stage == 'prepare':
        W.require(args.old_complete is not None, 'Bind the exact old INTEGRAL_COMPLETE.json.')
        result = prepare(root, output, binding(root, args.old_complete), count=args.count,
            floor_mass=args.floor_mass, noise_seeds=args.noise_seed, guide_scale=args.guide_scale, batch_size=args.batch_size)
    elif args.stage == 'run':
        stopped = threading.Event()
        previous = signal.signal(signal.SIGINT, lambda *_: stopped.set())
        try:
            result = run(root, output, stop=stopped)
        finally:
            signal.signal(signal.SIGINT, previous)
    else:
        result = summarize(root, output); _save(output / 'result.json', result)
        result = {'result': binding(root, output / 'result.json'), 'status': result['status']}
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
