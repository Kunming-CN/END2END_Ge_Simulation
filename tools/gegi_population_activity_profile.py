"""Finite positive activity grids from complete saved marked-Poisson populations.

Leskela (2024), theorem 4.1/equation 4.1,
https://arxiv.org/html/2404.00294v2 : a positive constant intensity scale gives
log(dP_new/dP_old)=N*log(a)-(a-1)*Lambda. Counts include every zero mark.
The marginalized initial Ba stock death process uses its saved Lambda and the
associated Cs scale, not a new Cs count or an independently varied stock.

Only saved ordinary-IS row arithmetic runs. No old summarize, population draw,
native response, ADC score, selector or noise producer is invoked.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path

import gegi_population_selection_refinement as refinement

integral = refinement.integral
W = refinement.W
KIND = 'gegi_saved_population_activity_profile_v1'
DECLARATION_KIND = KIND+'_declaration'
SCOPE = ('Finite predeclared positive activity grid under the saved complete-parent marked-Poisson '
    'model, fixed geometry/source positions/isotopes/mark libraries/startup clocks/ADC union and '
    'noise target. The original Palm q and noise p/q remain unchanged. Both numerator and '
    'selection, including unknown upper contributions, are reweighted and divided by original N; '
    'never self-normalize or reuse the old selection denominator for a changed numerator. '
    'Paired population ESS/covariance/MCSE describe finite numerical estimates only. Small or '
    'zero empirical contrast/variance and double-precision cancellation do not establish absence '
    'of activity information or exact precision. No best source/activity, posterior, credible '
    'interval, position, accuracy or coverage is inferred; numerical/model limits remain unresolved.')
INHERITED = ('old_integral_completion', 'old_integral_result', 'old_integral_declaration',
    'proposal', 'target_population', 'observation', 'archive', 'selected_original_trigger_ids',
    'electronic_initial_state', 'common_measure', 'common_measure_sha256', 'source_families',
    'population_count', 'noise_draws_per_population')


def _positive(value):
    return integral._finite(value) and value > 0.


def _concentration(values, count, unknown_ids=()):
    positive = [value for value in values if value is not None]
    result = {'effective_sample_size': None, 'largest_fraction': None,
        'original_population_count': count, 'positive_known_terms': len(positive),
        'unknown_population_ids': list(unknown_ids),
        'scope': 'Concentration of saved known population contributions only; not an estimator normalization, convergence test or calibrated error.'}
    if positive:
        high = max(positive); scaled = [math.exp(value-high) for value in positive]
        total = math.fsum(scaled)
        result.update(effective_sample_size=total*total/math.fsum(value*value for value in scaled),
                      largest_fraction=max(scaled)/total)
    return result


def _catalog(read, target_binding, target, first_roster, first_parent):
    """Admit the saved rate/clock law, not a rebuilt simulation or mark library."""
    parent_target = read(target['parent_population'])
    W.require(target['kind'] == 'gegi_initial_inventory_and_parent_population_model_v1'
        and parent_target['kind'] == 'gegi_finite_parent_population_model_v1'
        and target['clock'] == parent_target['clock'] == 'acquisition_absolute_ns'
        and first_roster['population_model'] == target_binding
        and first_parent['population_model'] == target['parent_population'],
        'Activity reweighting requires the exact saved complete-parent/inventory Poisson target and absolute clock.')
    sources = first_parent['sources']; stocks = first_roster['inventories']
    W.require([row['id'] for row in sources] == [row['id'] for row in parent_target['sources']]
        and [row['id'] for row in stocks] == [row['id'] for row in target['inventories']]
        and len({row['id'] for row in sources+stocks}) == len(sources)+len(stocks),
        'Keep all distinct source/inventory IDs in their original complete measure.')
    source_map = {row['id']: row for row in sources}; families = []
    for spec, original in zip(sources, parent_target['sources'], strict=True):
        library = read(spec['library']); interval = spec['parent_birth_interval_ns']
        W.require(_positive(spec['activity_Bq']) and 'emitted_photons_per_second' not in spec
            and spec['source_contract']['particle'] == 'ion'
            and spec['source_contract']['initial_nuclei_per_primary'] == 1
            and spec['parent_birth_definition'] == 'initial_source_parent_decay_origin'
            and all(spec[key] == original[key] for key in original)
            and library['source_contract'] == spec['source_contract']
            and library['initial_parent_count'] == spec['initial_parent_count']
            and spec['expected_parent_count'] == spec['activity_Bq']*((interval[1]-interval[0])*1.e-9)
            and _positive(spec['expected_parent_count']),
            'Unsupported activity measure: require positive homogeneous nuclear-parent rates and unchanged complete marks/finite birth windows.')
        families.append({'family_kind': 'new_parent', 'family_id': spec['id'],
            'scale_source_id': spec['id'], 'baseline_activity_Bq': spec['activity_Bq'],
            'baseline_integrated_intensity': spec['expected_parent_count'],
            'interval_ns': deepcopy(interval), 'library': deepcopy(spec['library']),
            'source_position_global_mm': deepcopy(spec['source_position_global_mm']),
            'initial_mark_count': spec['initial_parent_count'], 'library_census': deepcopy(spec['library_census'])})
    for spec, original in zip(stocks, target['inventories'], strict=True):
        library = read(spec['library']); contract = spec['inventory_contract']; parameters = contract['parameters']
        associated = source_map.get(spec['associated_cs_source_id']); interval = spec['decay_interval_ns']
        W.require(associated is not None and all(spec[key] == original[key] for key in original)
            and associated['source_contract']['id'] == 'cs137_point_decay_v1'
            and contract['kind'] == 'gegi_initial_Ba137m_inventory_v1'
            and contract['policy'] == 'secular_equilibrium_poisson_daughters_v1'
            and contract['source_id'] == 'cs137_point_decay_v1'
            and W.digest(parameters) == contract['parameters_sha256']
            and W.digest(contract) == spec['inventory_contract_sha256'] == library['inventory_contract_sha256']
            and contract == library['inventory_contract']
            and library['source_family'] == 'initial_Ba137m_inventory_decay'
            and library['source_contract']['id'] == 'ba137m_initial_inventory_v1'
            and associated['activity_Bq'] == contract['cs137_activity_Bq']
            and associated['source_position_global_mm'] == contract['position_global_mm'] == spec['source_position_global_mm']
            and spec['initial_time_ns'] <= interval[0] < interval[1]
            and associated['parent_birth_interval_ns'][0] >= spec['initial_time_ns']
            and spec['relative_decay_interval_ns'] == [value-spec['initial_time_ns'] for value in interval]
            and _positive(spec['lambda_per_ns']) and spec['lambda_per_ns'] == parameters['lambda_per_ns']
            and spec['lambda_per_ns'] == 1./parameters['mean_lifetime_ns']
            and spec['mean_initial_nuclei'] == contract['mean_initial_nuclei']
            and contract['initial_mean_decay_rate_per_s'] == contract['cs137_activity_Bq']*parameters['feeding_probability']
            and contract['mean_initial_nuclei'] == contract['initial_mean_decay_rate_per_s']*parameters['mean_lifetime_ns']*1.e-9
            and _positive(spec['expected_deaths']),
            'Unsupported inventory scaling: require the saved marginalized Poisson Ba deaths with pinned linear Cs-equilibrium law, clocks and complete independent marks.')
        families.append({'family_kind': 'initial_inventory', 'family_id': spec['id'],
            'scale_source_id': spec['associated_cs_source_id'],
            'baseline_integrated_intensity': spec['expected_deaths'],
            'baseline_mean_initial_nuclei': spec['mean_initial_nuclei'],
            'baseline_initial_mean_decay_rate_per_s': contract['initial_mean_decay_rate_per_s'],
            'lambda_per_ns': spec['lambda_per_ns'], 'initial_time_ns': spec['initial_time_ns'],
            'interval_ns': deepcopy(interval), 'library': deepcopy(spec['library']),
            'inventory_contract_sha256': spec['inventory_contract_sha256'],
            'initial_mark_count': spec['initial_daughter_count'], 'library_census': deepcopy(spec['library_census']),
            'intensity_integral_rule': 'Reuse the saved expected_deaths=Nbar*exp(-lambda*lo)*[-expm1(-lambda*(hi-lo))]. Only Nbar scales with associated Cs activity.',
            'count_rule': 'Count finite-window initial-stock deaths, including zero marks. Marginalized unobserved stock nuclei are not new Cs parents.'})
    return sources, stocks, families


def _population(row, roster, parent, sources, stocks, target):
    W.require(roster['kind'] == 'gegi_saved_inventory_and_parent_population_roster_v1'
        and parent['kind'] == 'gegi_saved_complete_parent_population_roster_v1'
        and roster['inventories'] == stocks and parent['sources'] == sources
        and roster['population_model'] == row['target_population']
        and parent['population_model'] == target['parent_population']
        and parent['clock'] == roster['clock'] == target['clock']
        and roster['importance_sampling']['proposal'] == row['proposal']
        and roster['importance_sampling']['proposal_scheme'] == 'fixed_anchor_palm_mixture_v1',
        'Retain the complete original Palm population, common marks and clocks; proposal generation labels never select a subpopulation.')
    counts = []
    for kind, entries, specifications, key, id_key, total_key, zero_key, nonzero_key in (
        ('new_parent', parent['parents'], sources, 'source_id', 'population_parent_id',
            'drawn_initial_parents', 'zero_deposit_parents', 'nonzero_deposit_parents'),
        ('initial_inventory', roster['initial_daughters'], stocks, 'inventory_id', 'population_daughter_id',
            'drawn_initial_daughter_deaths', 'zero_deposit_deaths', 'nonzero_deposit_deaths')):
        ledger = parent['source_counts'] if kind == 'new_parent' else roster['inventory_counts']
        W.require([entry[id_key] for entry in entries] == list(range(len(entries)))
            and {entry[key] for entry in entries} <= {spec['id'] for spec in specifications}
            and [entry[key] for entry in ledger] == [spec['id'] for spec in specifications],
            'Keep every original complete population ID, including zero marks and zero-count families.')
        for spec, saved in zip(specifications, ledger, strict=True):
            selected = [entry for entry in entries if entry[key] == spec['id']]
            zero = sum(entry['deposition_status'] == 'zero_deposit' for entry in selected)
            unknown_deposition = sum(entry['deposition_status'] not in ('zero_deposit', 'nonzero_deposit') for entry in selected)
            mean_key = 'expected_parent_count' if kind == 'new_parent' else 'expected_deaths'
            W.require(saved[total_key] == len(selected) and saved[zero_key] == zero
                and saved[nonzero_key] == len(selected)-zero and saved[mean_key] == spec[mean_key]
                and all(entry['library'] == spec['library'] for entry in selected),
                'Count every realized parent/death from the full original roster; response failures cannot become zero parents.')
            lower, upper = spec['parent_birth_interval_ns'] if kind == 'new_parent' else spec['decay_interval_ns']
            time_key = 'parent_birth_absolute_ns' if kind == 'new_parent' else 'decay_absolute_ns'
            W.require(all(lower <= entry[time_key] < upper for entry in selected), 'A retained population time left its original finite support.')
            if kind == 'initial_inventory':
                W.require(all(entry['origin'] == 'initial_daughter_inventory' and entry['new_parent_decay_id'] is None
                    for entry in selected), 'Initial Ba deaths must remain separate from new Cs parent cascades.')
            counts.append({'family_kind': kind, 'family_id': spec['id'],
                'scale_source_id': spec['id'] if kind == 'new_parent' else spec['associated_cs_source_id'],
                'complete_count': len(selected), 'zero_deposit_count': zero,
                'nonzero_deposit_count': len(selected)-zero, 'unknown_deposition_status_count': unknown_deposition,
                'baseline_integrated_intensity': spec[mean_key]})
    W.require(parent['counts']['drawn_initial_parents'] == len(parent['parents'])
        and roster['counts']['new_source_parent_decays'] == len(parent['parents'])
        and roster['counts']['initial_daughter_deaths'] == len(roster['initial_daughters']),
        'Original complete-parent/inventory denominators must match the actual retained entries.')
    return {'id': row['id'], 'population_roster': deepcopy(row['population_roster']),
        'new_parent_roster': deepcopy(roster['new_parent_roster']), 'family_counts': counts,
        'complete_counts': deepcopy(roster['counts']), 'parent_counts': deepcopy(parent['counts']),
        'original_parent_ids': {'first': 0 if parent['parents'] else None,
            'last': len(parent['parents'])-1 if parent['parents'] else None, 'count': len(parent['parents'])},
        'original_inventory_death_ids': {'first': 0 if roster['initial_daughters'] else None,
            'last': len(roster['initial_daughters'])-1 if roster['initial_daughters'] else None,
            'count': len(roster['initial_daughters'])}}


def _ratio(numerator, selection):
    ln, ls = numerator['log_known_estimate'], selection['log_known_estimate']
    un, us = numerator['log_known_plus_unknown_upper_estimate'], selection['log_known_plus_unknown_upper_estimate']
    return {'status': 'known_part_ratio_available' if ln is not None and ls is not None else 'unavailable_nonpositive_known_estimate',
        'log_ratio_known_part': None if ln is None or ls is None else ln-ls,
        'log_unknown_envelope_lower': None if ln is None or us is None else ln-us,
        'log_unknown_envelope_upper': None if un is None or ls is None else un-ls,
        'lower_is_zero': ln is None and us is not None, 'upper_unbounded': ls is None,
        'unknown_contributions_present': bool(numerator['unknown_population_ids'] or selection['unknown_population_ids']),
        'scope': 'Completion envelope for finite ordinary-IS estimates only, not confidence/coverage; neither lane is clamped or self-normalized.'}


def _point(spec, saved, populations, sources, families):
    scales = {row['source_id']: row['scale'] for row in spec['source_activity_scales']}
    baseline = all(value == 1. for value in scales.values())
    n = saved['population_count']; rows = deepcopy(saved['rows']); population_rows = []
    for row, population in zip(rows, populations, strict=True):
        count_terms, compensators, terms = [], [], []
        for counts in population['family_counts']:
            scale = scales[counts['scale_source_id']]
            count_term = 0. if scale == 1. else counts['complete_count']*math.log(scale)
            compensator = 0. if scale == 1. else (scale-1.)*counts['baseline_integrated_intensity']
            W.require(math.isfinite(count_term) and math.isfinite(compensator), 'Activity RN terms exceed finite log representation; do not truncate the target.')
            count_terms.append(count_term); compensators.append(compensator)
            terms.append({**deepcopy(counts), 'scale': scale, 'count_log_scale': count_term,
                          'compensator_change': compensator, 'log_density_ratio_term': count_term-compensator})
        log_rn = 0. if baseline else math.fsum([*count_terms, *(-value for value in compensators)])
        W.require(math.isfinite(log_rn), 'The complete population activity RN log factor must remain finite.')
        if not baseline:
            for key in ('log_importance_weight', 'log_weighted_numerator', 'log_unknown_numerator_upper',
                        'log_weighted_selection', 'log_unknown_selection_upper'):
                if row[key] is not None:
                    row[key] += log_rn
                    W.require(math.isfinite(row[key]), 'Reweighted saved terms must retain finite logs, not silent overflow/zero.')
        population_rows.append({**deepcopy(population), 'log_radon_nikodym': log_rn,
            'count_log_scale_sum': math.fsum(count_terms), 'compensator_change_sum': math.fsum(compensators),
            'family_terms': terms, 'proposal_changed': False, 'noise_importance_ratio_changed': False})
    unknown_n = deepcopy(saved['numerator']['unknown_population_ids'])
    unknown_s = deepcopy(saved['selection']['unknown_population_ids'])
    if baseline:
        numerator, selection, ratio, error = (deepcopy(saved[key]) for key in
            ('numerator', 'selection', 'conditional_diagnostic', 'numerical_error'))
    else:
        def lane(known, upper, unknown_ids):
            return integral._mean([row[known] for row in rows if row[known] is not None],
                [row[upper] for row in rows if row[upper] is not None], n, unknown_ids)
        numerator = lane('log_weighted_numerator', 'log_unknown_numerator_upper', unknown_n)
        selection = lane('log_weighted_selection', 'log_unknown_selection_upper', unknown_s)
        ratio = _ratio(numerator, selection)
        error = refinement._paired(rows, numerator['log_known_estimate'], selection['log_known_estimate'], bool(unknown_n or unknown_s))
    activities = []
    for source in sources:
        activity = source['activity_Bq']*scales[source['id']]
        W.require(_positive(activity), 'The new positive source activity must be finitely representable in Bq.')
        activities.append({'source_id': source['id'], 'scale': scales[source['id']],
            'baseline_activity_Bq': source['activity_Bq'], 'activity_Bq': activity})
    inventory = [{**deepcopy(family), 'scale': scales[family['scale_source_id']],
        'integrated_intensity': family['baseline_integrated_intensity']*scales[family['scale_source_id']]}
        for family in families if family['family_kind'] == 'initial_inventory']
    return {'id': spec['id'], 'source_activity_scales': deepcopy(spec['source_activity_scales']),
        'is_baseline': baseline, 'status': 'numerically_unresolved_finite_activity_grid_point',
        'source_activities_Bq': activities, 'associated_inventory': inventory,
        'population_count': n, 'noise_draws_per_population': saved['noise_draws_per_population'],
        'rows': rows, 'population_rows': population_rows, 'numerator': numerator, 'selection': selection,
        'conditional_diagnostic': ratio, 'numerical_error': error,
        'unknown_contributions_present': bool(unknown_n or unknown_s),
        'concentration': {'outer_importance': _concentration([row['log_importance_weight'] for row in rows], n),
            'numerator': _concentration([row['log_weighted_numerator'] for row in rows], n, unknown_n),
            'selection': _concentration([row['log_weighted_selection'] for row in rows], n, unknown_s)},
        'baseline_values_reused_verbatim': baseline}


def _grid_covariance(points):
    n = points[0]['population_count']; vectors = []
    for point in points:
        ln = point['numerator']['log_known_estimate']; ls = point['selection']['log_known_estimate']
        if n < 2 or ln is None or ls is None:
            vectors.append(None)
        else:
            vector = [(0. if row['log_weighted_numerator'] is None else math.exp(row['log_weighted_numerator']-ln))
                -(0. if row['log_weighted_selection'] is None else math.exp(row['log_weighted_selection']-ls))
                for row in point['rows']]
            average = math.fsum(vector)/n
            vectors.append([value-average for value in vector])
    matrix = [[None if left is None or right is None else math.fsum(a*b for a,b in zip(left,right,strict=True))/(n*(n-1))
        for right in vectors] for left in vectors]
    contrasts = []
    for left_index, right_index in itertools.combinations(range(len(points)), 2):
        left, right = points[left_index], points[right_index]
        a, b = left['conditional_diagnostic']['log_ratio_known_part'], right['conditional_diagnostic']['log_ratio_known_part']
        variance = None if vectors[left_index] is None or vectors[right_index] is None else math.fsum(
            (r-l)**2 for l,r in zip(vectors[left_index],vectors[right_index],strict=True))/(n*(n-1))
        unknown = left['unknown_contributions_present'] or right['unknown_contributions_present']
        formal = (variance is not None and variance > 0. and not unknown
            and left['numerical_error']['first_order_log_ratio_mcse'] is not None
            and right['numerical_error']['first_order_log_ratio_mcse'] is not None)
        contrasts.append({'left_id': left['id'], 'right_id': right['id'],
            'log_ratio_right_minus_left': None if a is None or b is None else b-a,
            'empirical_first_order_log_contrast_mcse': None if variance is None else math.sqrt(variance),
            'first_order_log_contrast_mcse': math.sqrt(variance) if formal else None,
            'status': 'known_part_first_order_finite_population_limitation' if formal else 'unavailable_unknown_or_zero_empirical_variance',
            'unknown_contributions_present': unknown})
    return {'status': 'computed_known_part_first_order_only' if any(vector is not None for vector in vectors) else 'unavailable',
        'grid_ids': [point['id'] for point in points], 'covariance_matrix': matrix,
        'grid_pair_contrasts': contrasts,
        'scope': 'Same complete populations pair every grid point and both lanes; inner weighted-noise variation is already included, not added twice. Sample covariance divided by original N. Zero differences/variance may reflect finite samples and floating cancellation, never exact precision or no activity information.'}


def summarize(root, declaration):
    """Read completed refinement/rosters and evaluate one declared positive grid."""
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND, 'Declare a finite complete-parent activity profile.')
    read, bound, dependencies = refinement._reader(root)
    saved = read(declaration['source_refinement'])
    receipt_path = bound(declaration['source_refinement']).parent/'COMPLETE.json'
    receipt_binding = refinement.binding(root, receipt_path); receipt = read(receipt_binding)
    W.require(saved['kind'] == refinement.KIND and receipt['kind'] == refinement.KIND+'_completion'
        and receipt['status'] == 'completed_new_weighted_selection' and receipt['result'] == declaration['source_refinement']
        and receipt['plan'] == saved['plan'] and saved['target_population'] == declaration['target_population']
        and saved['selected_original_trigger_ids'] == declaration['selected_original_trigger_ids']
        and W.digest(saved['common_measure']) == saved['common_measure_sha256'],
        'Bind the exact completed weighted-selection result, full original IDs and unchanged common measure.')
    plan = read(saved['plan']); old = read(saved['old_integral_result']); completion = read(saved['old_integral_completion'])
    proposal = read(saved['proposal']); target = read(saved['target_population'])
    W.require(plan['kind'] == refinement.PLAN_KIND and completion['kind'] == refinement.OLD_COMPLETE
        and completion['result'] == saved['old_integral_result'] and completion['declaration'] == saved['old_integral_declaration']
        and proposal['kind'] == integral.PROPOSAL_KIND and proposal['target_population'] == saved['target_population']
        and all(plan[key] == saved[key] for key in ('proposal', 'target_population', 'observation', 'archive',
            'selected_original_trigger_ids', 'electronic_initial_state', 'population_count', 'noise_draws_per_population'))
        and old['common_measure'] == saved['common_measure'] and old['population_count'] == saved['population_count']
        and len(saved['rows']) == len(plan['rows']) == len(old['rows']) == saved['population_count']
        and [row['id'] for row in saved['rows']] == [row['id'] for row in plan['rows']] == [row['id'] for row in old['rows']]
        and len({row['id'] for row in saved['rows']}) == saved['population_count'],
        'Keep the same complete original populations, Palm proposal, union target and fixed inner/outer denominators.')
    populations = []; sources = stocks = families = None
    for row, original in zip(saved['rows'], old['rows'], strict=True):
        W.require(row['population_roster'] == original['population_roster']
            and all(row[key] == original[key] for key in ('weight', 'numerator', 'log_importance_weight',
                'log_weighted_numerator', 'log_unknown_numerator_upper', 'population_seed')),
            'Reuse original weighted numerators and explicit original unknown upper terms, never infer unknownness from a null alone.')
        weight = read(row['weight']); selected = read(row['new_selection']); numerator = read(row['numerator'])
        W.require(weight['population_roster'] == row['population_roster'] and weight['proposal'] == saved['proposal']
            and weight['target_population'] == saved['target_population']
            and weight['log_importance_weight'] == row['log_importance_weight']
            and selected['common_target'] == numerator['common_target']
            and selected['common_target_sha256'] == row['response_specific_common_target_sha256']
            and selected['noise_seed'] == row['new_noise_seed'] and selected['declared_draws'] == saved['noise_draws_per_population']
            and selected['floor_mass'] == saved['floor_mass'] and selected['guide_scale'] == saved['guide_scale'],
            'Activity scaling cannot change a realized population response, original ADC/noise target or saved p_noise/q_noise.')
        roster = read(row['population_roster']); parent = read(roster['new_parent_roster'])
        if sources is None:
            sources, stocks, families = _catalog(read, saved['target_population'], target, roster, parent)
        metadata = {**row, 'proposal': saved['proposal'], 'target_population': saved['target_population']}
        population = _population(metadata, roster, parent, sources, stocks, target)
        population.update(numerator_status=numerator['status'], selection_status=selected['status'],
            unknown_numerator_factor=row['id'] in saved['numerator']['unknown_population_ids'],
            unknown_selection_factor=row['id'] in saved['selection']['unknown_population_ids'],
            selected_noise_draws=row['selected_draws'], unknown_noise_draws=row['unknown_draws'],
            evaluated_noise_draws=row['new_noise_draws_evaluated'])
        populations.append(population)
    grid = declaration['activity_grid']; source_ids = [source['id'] for source in sources]
    W.require(type(grid) is list and bool(grid) and all(type(point.get('id')) is str and point['id'] for point in grid)
        and len({point['id'] for point in grid}) == len(grid), 'Declare a finite nonempty grid with unique explicit point IDs.')
    for point in grid:
        W.require(type(point['source_activity_scales']) is list
            and [row['source_id'] for row in point['source_activity_scales']] == source_ids
            and all(_positive(row['scale']) for row in point['source_activity_scales']),
            'Every point needs an explicit positive finite scale for every new-parent source, in original order; inventory scale is derived from Cs.')
    tuples = [tuple(row['scale'] for row in point['source_activity_scales']) for point in grid]
    W.require(len(set(tuples)) == len(tuples) and tuples.count(tuple(1. for _ in source_ids)) == 1,
              'Keep one exact all-one baseline and distinct predeclared finite activity vectors; no zero-rate boundary or result-selected grid.')
    points = [_point(point, saved, populations, sources, families) for point in grid]
    return {'kind': KIND, 'status': 'numerically_unresolved_finite_population_activity_profile',
        'source_refinement': deepcopy(declaration['source_refinement']), 'source_refinement_completion': receipt_binding,
        'source_plan': deepcopy(saved['plan']), **{key: deepcopy(saved[key]) for key in INHERITED},
        'activity_grid': deepcopy(grid), 'baseline_grid_index': next(index for index, point in enumerate(points) if point['is_baseline']),
        'activity_measure': {'status': 'exact_positive_scale_common_measure', 'families': families,
            'law': 'log(dP_new/dP_old)=sum_f[N_f*log(a_source(f))-(a_source(f)-1)*Lambda_f]',
            'inventory_rule': 'Initial Ba finite-window deaths use their own saved Lambda and linked Cs scale; not new Cs parents or an independently varied initial stock.',
            'proposal_rule': 'Original full-support Palm q and saved noise p/q remain fixed. Reweight both lanes and unknown uppers, divide by original population N; no self-normalization.'},
        'points': points, 'grid_pair_covariance': _grid_covariance(points),
        'input_bindings': list(dependencies.values()),
        'source_sha256': {'tools/'+Path(module.__file__).name: W.sha(module.__file__) for module in (refinement, integral)}
            | {'tools/'+Path(__file__).name: W.sha(__file__)},
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0,
        'new_scores': 0, 'new_normalizations': 0, 'scope': SCOPE}


def write_profile(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
              'Keep the explicit declaration and new saved profile inside this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The activity declaration changed during saved arithmetic.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
            'points': len(result['points']), 'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('profile',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_profile(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
