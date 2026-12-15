"""Finite positive decay and emission rate grids from complete saved Poisson populations.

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
import gegi_paired_log_moments as paired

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


def _photon(source):
    return source['source_contract']['id']=='gegi_mono_gamma_v1'


def _scales(point):
    """Only the dimensionless factors share a map. Physical units stay separate."""
    return {r['source_id']:r['scale'] for r in point['source_activity_scales']+point.get('photon_rate_scales',[])}


def _rate_terms(spec,library):
    if not _photon(spec):
        W.require('emitted_photons_per_second' not in spec and _positive(spec.get('activity_Bq'))
                  and spec['source_contract']['particle']=='ion' and spec['source_contract']['initial_nuclei_per_primary']==1
                  and spec['parent_birth_definition']=='initial_source_parent_decay_origin',
                  'Nuclear sources require a positive activity in Bq at the original decay origin.')
        return spec['activity_Bq'],dict(baseline_activity_Bq=spec['activity_Bq'])
    import gegi_photon_background_input as photons
    contract=photons.photon_contract(spec['source_contract'])
    W.require('activity_Bq' not in spec and _positive(spec.get(photons.RATE_UNIT))
              and spec['parent_birth_definition']=='emitted_photon_origin'
              and spec['temporal_contract']==library['temporal_contract']==contract
              and spec['source_family']==library['source_family']==photons.SOURCE_FAMILY
              and spec['rate_unit']==library['rate_unit']==photons.RATE_UNIT
              and spec['root_entity']==library['root_entity']=='emitted_photon'
              and spec['emitted_photon_count']==library['emitted_photon_count']==spec['initial_parent_count']
              and library['selection']==photons.SELECTION and library['role']==photons.ROLE
              and library['count_unit']=='emitted gamma',
              'Bind every original monoenergetic emission and its emission clock, with a positive photon rate.')
    return spec[photons.RATE_UNIT],dict(baseline_emitted_photons_per_second=spec[photons.RATE_UNIT],
        root_entity='emitted_photon',rate_unit=photons.RATE_UNIT,energy_keV=contract['energy_keV'])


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
        rate,fields = _rate_terms(spec,library)
        W.require(all(spec[key] == original[key] for key in original)
            and library['source_contract'] == spec['source_contract']
            and library['initial_parent_count'] == spec['initial_parent_count']
            and spec['expected_parent_count'] == rate*((interval[1]-interval[0])*1.e-9)
            and _positive(spec['expected_parent_count']),
            'Require positive homogeneous rates, unchanged complete source marks and the original finite windows.')
        families.append({'family_kind': 'new_parent', 'family_id': spec['id'],
            'scale_source_id': spec['id'], **fields,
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
            elif _photon(spec):
                W.require(all(entry['parent_birth_definition']=='emitted_photon_origin' and
                              entry['source_parent_identity']==[spec['library_id'],entry['library_parent_id']]
                              and 0<=entry['library_parent_id']<spec['emitted_photon_count'] for entry in selected),
                          'Preserve each complete photon mark and original absolute emission clock.')
            counts.append({'family_kind': kind, 'family_id': spec['id'],
                **({'root_entity':'emitted_photon','rate_unit':'emitted_photons_per_second'}
                   if kind=='new_parent' and _photon(spec) else {}),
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
    scales = _scales(spec)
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
    activities,emissions = [],[]
    for source in sources:
        if _photon(source):
            rate=source['emitted_photons_per_second']
            scaled=rate*scales[source['id']]
            W.require(_positive(scaled),'The emitted photon rate must remain positive and finite.')
            emissions.append(dict(source_id=source['id'],scale=scales[source['id']],energy_keV=source['source_contract']['energy_keV'],
                                  baseline_emitted_photons_per_second=rate,emitted_photons_per_second=scaled))
            continue
        activity = source['activity_Bq']*scales[source['id']]
        W.require(_positive(activity), 'The new positive source activity must be finitely representable in Bq.')
        activities.append({'source_id': source['id'], 'scale': scales[source['id']],
            'baseline_activity_Bq': source['activity_Bq'], 'activity_Bq': activity})
    inventory = [{**deepcopy(family), 'scale': scales[family['scale_source_id']],
        'integrated_intensity': family['baseline_integrated_intensity']*scales[family['scale_source_id']]}
        for family in families if family['family_kind'] == 'initial_inventory']
    return {'id': spec['id'], 'source_activity_scales': deepcopy(spec['source_activity_scales']),
        **(dict(photon_rate_scales=deepcopy(spec['photon_rate_scales']),photon_rates=emissions) if emissions else {}),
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


def _grid_moment(point,baseline):
    """Shift the original lanes before adding count terms. Absolute estimates stay intact."""
    counts=point['population_rows']
    n=baseline['population_count']
    ids=[row['id'] for row in baseline['rows']]
    W.require(len(ids)==n==point['population_count'] and ids==[v['id'] for v in counts]==[v['id'] for v in point['rows']],
              'Pair the same populations at each grid point.')
    # A common compensator and any common count offset cancel within the
    # conditional ratio. Both remain in the original lane means and bounds.
    offset='count_log_scale_sum'
    if 'component_ids' in point:
        # The compensator now varies across the photon-rate components.
        # Retain it inside every log-sum before applying a common shift.
        offset='log_mixture_density_ratio'
    else:
        W.require(len({v['compensator_change_sum'] for v in counts})==1,
                  'A fixed rate point requires one integrated intensity change.')
    ref=counts[0][offset]
    lanes=[]
    relative_sums=[]
    for key in ('log_weighted_numerator','log_weighted_selection'):
        values=[r[key] for r in baseline['rows']]
        high=max((x for x in values if x is not None),default=None)
        shifted=[None if x is None else math.fsum([x,-high,c[offset],-ref])
                 for x,c in zip(values,counts,strict=True)]
        lanes.append(shifted)
        if high is not None:
            top=max(x for x in shifted if x is not None)
            relative_sums.append((top,math.log(math.fsum(math.exp(x-top) for x in shifted if x is not None))))
    unknown=list(dict.fromkeys(point['numerator']['unknown_population_ids']+point['selection']['unknown_population_ids']))
    W.require(bool(unknown)==point['unknown_contributions_present'],'Retain unknown population IDs in both lanes.')
    result=paired.paired_log_moments(*lanes,count=n,unknown_population_ids=unknown)
    result['grid_id']=point['id']
    result['relative_log_ratio_terms']=None if len(relative_sums)!=2 else [
        *relative_sums[0],-relative_sums[1][0],-relative_sums[1][1]]
    return result


def _covariance(left,right,n):
    if 'rows' not in left or 'rows' not in right:
        return None
    terms=[]
    for a,b in zip(left['rows'],right['rows'],strict=True):
        sign=a['influence_sign']*b['influence_sign']
        if sign:
            terms.append((sign,a['ln_absolute_influence']+b['ln_absolute_influence']))
    sign,logabs=paired._signed_sum(terms)
    logabs=logabs-math.log(n)-math.log(n-1) if sign else None
    linear=sign*math.exp(logabs) if sign else 0.
    underflow=bool(sign and linear==0.)
    return dict(sign=sign,ln_absolute_covariance=logabs,linear=None if underflow else linear,linear_underflow=underflow)


def _grid_contrast(left,right,n):
    a,b=left['relative_log_ratio_terms'],right['relative_log_ratio_terms']
    delta=None if a is None or b is None else math.fsum([*b,*(-x for x in a)])
    return dict(paired_contrast_error(left,right,n),left_id=left['grid_id'],right_id=right['grid_id'],
                log_ratio_right_minus_left=delta)


def paired_contrast_error(left,right,n):
    """Subtract signed influences for an explicitly aligned original population pair."""
    unknown=bool(left['unknown_population_ids'] or right['unknown_population_ids'])
    out=dict(unknown_contributions_present=unknown,first_order_log_contrast_mcse=None,
             empirical_first_order_log_contrast_mcse=None,ln_empirical_first_order_log_contrast_mcse=None,
             linear_mcse_underflow=False,status='unavailable_missing_paired_moments')
    if 'rows' not in left or 'rows' not in right:
        return out
    W.require(n>=2 and all(m['population_count']==n and
              [r['row_ordinal'] for r in m['rows']]==list(range(n)) for m in (left,right)),
              'A paired contrast requires all original numerical influences in the same order.')
    squares=None
    for u,v in zip(left['rows'],right['rows'],strict=True):
        sign,logabs=paired._signed_sum([(v['influence_sign'],v['ln_absolute_influence']),
                                        (-u['influence_sign'],u['ln_absolute_influence'])])
        if sign:
            squares=paired._logadd(squares,2.*logabs)
    if squares is None:
        return dict(out,status='unavailable_zero_empirical_contrast_variance',empirical_first_order_log_contrast_mcse=0.)
    logse=.5*(squares-math.log(n)-math.log(n-1))
    se=math.exp(logse)
    formal=not unknown and all(r['status']=='available_first_order_empirical_log_moment' for r in (left,right))
    return dict(out,ln_empirical_first_order_log_contrast_mcse=logse,linear_mcse_underflow=se==0.,
                empirical_first_order_log_contrast_mcse=se or None,first_order_log_contrast_mcse=se if formal and se else None,
                status='known_part_first_order_finite_population_limitation' if formal else 'unavailable_unknown_or_zero_empirical_variance')


def _grid_covariance(points,baseline=None,*,saved_baseline_moment=None):
    if baseline is None:
        baseline,=(p for p in points if p['is_baseline'])
    n=baseline['population_count']
    moments=[]
    for point in points:
        if point is not baseline or saved_baseline_moment is None:
            moments.append(_grid_moment(point,baseline))
            continue
        # At unit rates both count shifts vanish. The persisted lane maxima
        # are precisely the reference offsets used by _grid_moment.
        moment=deepcopy(saved_baseline_moment)
        W.require(moment['population_count']==n and point['is_baseline'] and
                  all(c['log_radon_nikodym']==c['count_log_scale_sum']==0. for c in point['population_rows']),
                  'Only the unchanged unit-rate calculation supplies a saved paired moment.')
        norm=moment.get('normalization') or {}
        terms=[(norm.get(k) or {}).get('ln_relative_sum') for k in ('numerator','denominator')]
        moment.update(grid_id=point['id'],relative_log_ratio_terms=(
            None if None in terms else [0.,terms[0],0.,-terms[1]]))
        moments.append(moment)
    matrix=[[_covariance(a,b,n) for b in moments] for a in moments]
    return dict(status='computed_known_part_first_order_only' if any('rows' in v for v in moments) else 'unavailable',
        grid_ids=[p['id'] for p in points],population_ids=[r['id'] for r in baseline['rows']],
        covariance_matrix=[[None if cell is None else cell['linear'] for cell in row] for row in matrix],
        signed_log_covariance=matrix,paired_moments=moments,
        grid_pair_contrasts=[_grid_contrast(a,b,n) for a,b in itertools.combinations(moments,2)],
        scope='Known parts on the original shared populations. Subtract paired influences in signed log space. '
              'Relative terms omit common offsets only for grid differences. Absolute lane estimates keep the full '
              'density correction. Inner noise is included once. Tiny error or zero variance cannot establish precision.')


def _background_groups(grid,prior):
    """One external rate vector for the whole acquisition, before observing the group."""
    W.require(type(prior) is dict and set(prior)=={'kind','components'}
              and prior['kind']=='common_external_rate_prior_before_observation'
              and type(prior['components']) is list and len(prior['components'])>=2,
              'Declare at least two external rate vectors with one common pre-observation law.')
    components=prior['components']
    W.require(all(type(r) is dict and set(r)=={'photon_rate_scales','mass'} and r['photon_rate_scales']
                  and _positive(r['mass']) for r in components)
              and math.isclose(math.fsum(r['mass'] for r in components),1.,rel_tol=0.,abs_tol=1.e-14),
              'Declare a positive normalized mass for every external photon-rate vector.')
    groups={}
    for point in grid:
        nuclear=tuple((r['source_id'],r['scale']) for r in point['source_activity_scales'])
        entries=groups.setdefault(nuclear,[None]*len(components))
        indices=[i for i,r in enumerate(components) if r['photon_rate_scales']==point.get('photon_rate_scales')]
        W.require(len(indices)==1 and entries[indices[0]] is None,
                  'Every rate point must match exactly one declared background vector.')
        entries[indices[0]]=point
    W.require(all(all(group) for group in groups.values()),
              'Use the same complete external-rate support for each nuclear hypothesis. Never drop a grid point.')
    return list(groups.values())


def _rate_mixture(group,weights,baseline):
    """One shared rate vector for the whole observation, integrated before conditioning."""
    n=baseline['population_count']
    rows=[]
    counts=[]
    for i,base in enumerate(baseline['rows']):
        W.require(all(base['id']==p['population_rows'][i]['id'] and
                      ('inactive_sources' in p or p['rows'][i]['id']==base['id']) for p in group),
                  'Retain the same saved population, selection and observation in every rate component.')
        # For fixed saved marks both lanes share the density correction.
        # Mixing before the ratio also preserves unknown upper contributions.
        # Only an explicit zero-intensity component can have zero density
        # here. The original positive grid, including its baseline, remains.
        terms=[]
        for w,p in zip(weights,group,strict=True):
            change=p['population_rows'][i]['log_radon_nikodym']
            if change is None:
                W.require('inactive_sources' in p,'A saved positive rate needs a finite log density.')
            else:
                terms.append(w+change)
        change=integral._logsum(terms)
        W.require(math.isfinite(change),'The population mixture density ratio must remain finite.')
        counts.append(dict(id=base['id'],log_mixture_density_ratio=change))
        row=dict(id=base['id'])
        for key in ('log_weighted_numerator','log_weighted_selection','log_unknown_numerator_upper','log_unknown_selection_upper'):
            row[key]=None if base[key] is None else base[key]+change
            W.require(row[key] is None or math.isfinite(row[key]),'Preserve every known and unknown mixture contribution.')
        rows.append(row)
    lanes={}
    for lane in ('numerator','selection'):
        unknown=baseline[lane]['unknown_population_ids']
        W.require(all(p[lane]['unknown_population_ids']==unknown for p in group if 'inactive_sources' not in p),
                  'Changing positive rates cannot remove an unknown population.')
        lanes[lane]=integral._mean([r['log_weighted_'+lane] for r in rows],
                                   [r['log_unknown_'+lane+'_upper'] for r in rows],n,deepcopy(unknown))
    ratio=_ratio(lanes['numerator'],lanes['selection'])
    return dict(component_ids=[p['id'] for p in group],population_count=n,population_rows=counts,rows=rows,
                **lanes,conditional_diagnostic=ratio,unknown_contributions_present=ratio['unknown_contributions_present'],
                concentration={k:_concentration([r['log_weighted_'+k] for r in rows],n,lanes[k]['unknown_population_ids'])
                               for k in lanes})


def _background_marginal(points,prior):
    if prior is None:
        return {}
    groups=_background_groups(points,prior)
    weights=[math.log(c['mass']) for c in prior['components']]
    baseline,=(p for p in points if p['is_baseline'])
    n=baseline['population_count']
    targets=[]
    for index,group in enumerate(groups):
        first=group[0]
        W.require(all(p['population_count']==n and p['source_activities_Bq']==first['source_activities_Bq']
                      and p['associated_inventory']==first['associated_inventory'] for p in group),
                  'Hold every isotope rate and the associated inventory fixed across the external-rate prior.')
        targets.append(dict(id='nuclear-'+str(index),source_activities_Bq=deepcopy(first['source_activities_Bq']),
                            associated_inventory=deepcopy(first['associated_inventory']),**_rate_mixture(group,weights,baseline)))
    return dict(background_marginal=dict(status='numerically_unresolved_external_rate_marginal',
        prior=deepcopy(prior),points=targets,population_count=n,grid_pair_covariance=_grid_covariance(targets,baseline),
        scope='One shared external rate vector is integrated before conditioning on the observed group. '
              'Original populations and positive rate support are unchanged. No per-trigger mixing or source ranking.'))


def validate_grid(grid,nuclei,photons,background_prior=None):
    """Validate dimensionless multipliers against separate ordered unit rosters."""
    W.require(type(grid) is list and grid and all(type(p) is dict and type(p.get('id')) is str
              and p['id'].strip() for p in grid) and len({p['id'] for p in grid})==len(grid),
              'Declare a nonempty grid with distinct point names.')
    ids=nuclei+photons
    W.require(nuclei and len(set(ids))==len(ids),'Keep distinct source IDs across the two rate units.')
    for point in grid:
        for key,ordered in (('source_activity_scales',nuclei),('photon_rate_scales',photons)):
            entries=point.get(key,[])
            W.require(type(entries) is list and all(type(r) is dict and set(r)=={'source_id','scale'}
                      and _positive(r['scale']) for r in entries) and [r['source_id'] for r in entries]==ordered,
                      'Declare one positive scale per source in original order within each rate unit. Inventory follows Cs.')
    tuples=[tuple(scales[sid] for sid in ids) for scales in map(_scales,grid)]
    W.require(len(set(tuples))==len(tuples) and tuples.count(tuple(1. for _ in ids))==1,
              'Keep one exact all-one baseline and distinct positive rate vectors.')
    if background_prior is not None:
        _background_groups(grid,background_prior)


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
    grid = declaration['activity_grid']
    nuclei=[s['id'] for s in sources if not _photon(s)]
    photons=[s['id'] for s in sources if _photon(s)]
    validate_grid(grid,nuclei,photons,declaration.get('background_prior'))
    points = [_point(point, saved, populations, sources, families) for point in grid]
    modules=[refinement,integral,paired]
    scope=SCOPE
    if photons:
        import gegi_photon_background_input as photon_input
        modules.append(photon_input)
        scope+=(' External photons use emissions per second at their original energy and position. '
                'The legacy roster count new_source_parent_decays counts all new origins, including emissions. '
                'Each family retains its own unit. No photon rate is converted to an isotope activity.')
    return {'kind': KIND, 'status': 'numerically_unresolved_finite_population_activity_profile',
        'source_refinement': deepcopy(declaration['source_refinement']), 'source_refinement_completion': receipt_binding,
        'source_plan': deepcopy(saved['plan']), **{key: deepcopy(saved[key]) for key in INHERITED},
        'activity_grid': deepcopy(grid), 'baseline_grid_index': next(index for index, point in enumerate(points) if point['is_baseline']),
        'activity_measure': {'status': 'exact_positive_scale_common_measure', 'families': families,
            'law': 'log(dP_new/dP_old)=sum_f[N_f*log(a_source(f))-(a_source(f)-1)*Lambda_f]',
            'inventory_rule': 'Initial Ba finite-window deaths use their own saved Lambda and linked Cs scale; not new Cs parents or an independently varied initial stock.',
            'proposal_rule': 'Original full-support Palm q and saved noise p/q remain fixed. Reweight both lanes and unknown uppers, divide by original population N; no self-normalization.'},
        'points': points, 'grid_pair_covariance': _grid_covariance(points),
        **_background_marginal(points,declaration.get('background_prior')),
        'input_bindings': list(dependencies.values()),
        'source_sha256': {'tools/'+Path(module.__file__).name: W.sha(module.__file__) for module in modules}
            | {'tools/'+Path(__file__).name: W.sha(__file__)},
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0,
        'new_scores': 0, 'new_normalizations': 0, 'scope': scope}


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
