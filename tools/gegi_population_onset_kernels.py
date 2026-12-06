"""Bind saved Co kernels and separately declared Ba proposal-only onset fits.

No physical population law is defined here. Kernels are normalized densities
inside their original finite local supports, translated to the original ADC
clock. Their inner uniform reference measure is not the Poisson population
prior. Every original parent/zero mass remains in that independently bound law.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

import gegi_digital_readout as digital
import gegi_empirical_parent_history as empirical
import gegi_parent_history_response as response
import gegi_parent_onset_proposal as onset
import scenario_workflow as W

KIND = 'gegi_population_onset_kernel_preparation_v1'
INDEX_KIND = 'gegi_population_onset_kernel_index_v1'
KERNEL_KIND = 'saved_complete_parent_onset_proposal'
SCOPE = ('Normalized numerical intensity-guide kernels only. Original source libraries, all parent '
    'IDs/zero priors, source activities, initial inventory and birth/death intensities remain in the '
    'separately bound physical population declaration. Existing Co q files/densities are unchanged. '
    'Ba guidance uses its complete initial-daughter decay-relative response, including original flight; '
    'it draws no second isomer lifetime. The local fit descriptor uniform reference is only a guide '
    'normalizer: never use its inner log_prior/log_p_minus_log_q as the population physical target. '
    'No source/history/event choice, new transport/native/noise/ADC likelihood or seed/count ladder.')


def _binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep population-guide inputs in this project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _bound(binding):
    W.require(type(binding) is dict and set(binding) == {'ref', 'sha256'}, 'Bind proposal inputs by exact ref/SHA256.')
    path = W.safe_path(W.ROOT, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'A population-guide input changed: '+binding['ref'])
    return path


def _read(binding):
    return W.read(_bound(binding))


def _new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as target:
        target.write(W.encoded(value)+b'\n')


def _sources():
    names = set(onset._sources()) | {Path(__file__).name,
        'gegi_empirical_parent_history.py', 'gegi_daughter_history_input.py'}
    return {'tools/'+name: W.sha(Path(__file__).with_name(name)) for name in sorted(names)}


def _interval(bounds):
    value = np.asarray(bounds, dtype=float)
    W.require(value.shape == (2,) and np.isfinite(value).all() and value[0] < value[1],
              'Use the explicit finite physical family interval on its original absolute clock.')
    return value.tolist()


def _model(wrapper, basis, parent, observation, interval, *, config, local_bounds):
    W.require(set(wrapper) == {'bindings', 'model'} and wrapper['bindings'] == basis,
              'Retain the exact saved wrapped proposal, source parent and declaring plan.')
    model = onset.validate(wrapper['model']); identity = model['parent_identity']
    W.require(model['observation_identity'] == observation and model['config'] == onset.checked_config(config) and
        model['prior']['bounds_ns'] == local_bounds and
        model['input_identity']['source_library_binding'] == basis['source_library_binding'] and
        identity['parent_id'] == parent['parent_id'] and
        all(parent.get(key) == value for key, value in identity.items()),
        'Bind the original parent/record/position and actual original-ID full ADC clock; never choose a truth history.')
    trigger = observation['trigger_time_ns']; lo, hi = model['prior']['bounds_ns']
    absolute = [trigger+lo, trigger+hi]
    W.require(interval[0] <= absolute[0] < absolute[1] <= interval[1],
              'The entire original normalized kernel support must fit the physical family interval; no clipping/renormalization.')
    return {'status': model['status'], 'trigger_time_ns': trigger,
        'local_support_ns': [lo, hi], 'absolute_support_ns': absolute,
        'shape': deepcopy(model['proposal']),
        'density_rule': 'log q_absolute(t) = onset.log_q(saved_model,t-original_trigger_time_ns); unchanged density, zero outside original support.'}


def prepare(output, target_population, co_arrival_plans, ba_library, *, reused_family_id,
            fitted_family_id, selected_original_trigger_ids, guide_local_bounds_ns, fit_config=None):
    """Metadata only: bind every existing Co q and all declared new Ba fits."""
    output = Path(output).resolve()
    W.require(output.is_relative_to(W.ROOT/'.local') and not (output/'plan.json').exists(),
              'Declare new guide work in a separate local root; preserve completed plans.')
    target = _read(target_population); parent_target = _read(target['parent_population'])
    ids = list(selected_original_trigger_ids); local = _interval(guide_local_bounds_ns)
    config = onset.checked_config(fit_config)
    W.require(target['kind'] == 'gegi_initial_inventory_and_parent_population_model_v1' and
        ids == target['selected_original_trigger_ids'] == parent_target['selected_original_trigger_ids'] and
        len(ids) == len(set(ids)) and len(co_arrival_plans) == len(ids),
        'Keep the complete original-ID group and original physical population declaration.')
    co_sources = [row for row in parent_target['sources'] if row['id'] == reused_family_id]
    ba_sources = [row for row in target['inventories'] if row['id'] == fitted_family_id]
    W.require(len(co_sources) == len(ba_sources) == 1 and ba_sources[0]['library'] == ba_library,
              'Explicitly name the original Co source and independent initial-Ba inventory family.')
    co_source, ba_source = co_sources[0], ba_sources[0]
    co_measure = empirical.load_measure(W.ROOT, co_source['library'])
    ba_measure = empirical.load_measure(W.ROOT, ba_library)
    co_header, ba_header = _read(co_source['library']), _read(ba_library)
    W.require(co_measure['source_contract']['id'] == 'co60_point_decay_v1' and
        ba_measure['source_contract']['id'] == 'ba137m_initial_inventory_v1',
        'Reuse actual Co parents and the separately admitted initial Ba decay family without relabeling source laws.')
    co_parents = {row['parent_id']: row for row in co_measure['parents'] if row['deposition_status'] == 'nonzero_deposit'}
    ba_parents = {row['parent_id']: row for row in ba_measure['parents'] if row['deposition_status'] == 'nonzero_deposit'}
    co_interval = _interval(co_source['parent_birth_interval_ns']); ba_interval = _interval(ba_source['decay_interval_ns'])
    reused, cases, observations, bindings = [], [], [], [target_population, target['parent_population'],
        co_source['library'], ba_library, *co_arrival_plans]
    seen = []
    for old_binding in co_arrival_plans:
        old = _read(old_binding); tid = old['original_trigger_id']; seen.append(tid)
        observation = old['common_target']['observation']
        W.require(old['kind'] == 'gegi_finite_parent_arrival_evaluation_v1' and
            old['selected_original_trigger_ids'] == ids and old['library'] == co_source['library'] and
            old['nonzero_parent_ids'] == list(co_parents) and observation['selected_original_trigger_ids'] == ids and
            observation['original_trigger_id'] == tid and observation['full_shape'] == [34,81],
            'Keep every original Co nonzero parent and all34x81 observed codes for each original ID.')
        W.require(old['native_response_identity'] == co_header['native_response_identity'] == ba_header['native_response_identity'],
                  'Every guide must retain the same declared native/field/arithmetic identity as the original ADC.')
        _bound(observation['observed']); _bound(observation['archive'])
        observations.append({'arrival_plan': deepcopy(old_binding), 'observation': deepcopy(observation),
            'native_response_identity': deepcopy(old['native_response_identity']),
            'native_channels': deepcopy(old['native_channels'])})
        for pid, parent in co_parents.items():
            path = _bound(old_binding).parent/'proposals'/('parent-'+str(pid)+'.json')
            wrapper_binding = _binding(path); wrapper = _read(wrapper_binding)
            basis = {'plan': old_binding, 'parent_id': pid, 'source_library_binding': co_source['library']}
            diagnostic = _model(wrapper, basis, parent, observation, co_interval,
                config=old['proposal_config'], local_bounds=old['arrival_prior']['bounds_ns'])
            reused.append({'id': 'co:'+str(pid)+':original:'+str(tid), 'family_kind': 'new_parent',
                'family_id': reused_family_id, 'library_parent_id': pid, 'original_trigger_id': tid,
                'kernel': {'kind': KERNEL_KIND, 'document_kind': 'wrapped', 'proposal': wrapper_binding},
                'numerical_diagnostic': diagnostic, 'new_fit': False})
            bindings.append(wrapper_binding)
        for pid in ba_parents:
            absolute = [observation['trigger_time_ns']+value for value in local]
            W.require(ba_interval[0] <= absolute[0] < absolute[1] <= ba_interval[1],
                      'Every proposed Ba guide window must lie fully within its original absolute death interval.')
            cases.append({'id': 'ba:'+str(pid)+':original:'+str(tid), 'family_kind': 'initial_inventory',
                'family_id': fitted_family_id, 'library_parent_id': pid, 'original_trigger_id': tid,
                'observation_index': len(observations)-1, 'local_guide_bounds_ns': deepcopy(local),
                'absolute_guide_support_ns': absolute, 'physical_family_interval_ns': ba_interval,
                'model_ref': (output/'barium'/('c'+str(tid))/('parent-'+str(pid)+'.json')).relative_to(W.ROOT).as_posix()})
    W.require(seen == ids, 'Retain the declared original-ID order without selecting/dropping observations.')
    plan = {'kind': KIND, 'target_population': deepcopy(target_population),
        'selected_original_trigger_ids': ids, 'reused_family_id': reused_family_id, 'fitted_family_id': fitted_family_id,
        'co_library': deepcopy(co_source['library']), 'ba_library': deepcopy(ba_library),
        'physical_family_intervals_ns': {'new_parent': co_interval, 'initial_inventory': ba_interval},
        'fit_config': config, 'guide_local_bounds_ns': local, 'observations': observations,
        'reused_kernels': reused, 'new_fit_cases': cases,
        'parent_denominators': {'co_initial': co_measure['initial_parent_count'],
            'ba_initial': ba_measure['initial_parent_count'], 'co_zero': co_measure['zero_aggregate']['count'],
            'ba_zero': ba_measure['zero_aggregate']['count']},
        'declared_counts': {'reused_co_kernels': len(reused), 'new_ba_proposal_fits': len(cases)},
        'input_bindings': bindings, 'source_sha256': _sources(), 'new_proposal_fits': 0,
        'new_onset_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0,
        'scope': SCOPE}
    _new(output/'plan.json', plan)
    return {'kind': KIND, 'status': 'prepared_only_no_fits', 'plan': _binding(output/'plan.json'),
        'declared_counts': plan['declared_counts'], 'fit_config': config, 'guide_local_bounds_ns': local}


def _open(output):
    output = Path(output).resolve(); plan = W.read(output/'plan.json')
    W.require(plan['kind'] == KIND and plan['source_sha256'] == _sources(),
              'Keep the frozen guide algorithm/configuration before any new fit.')
    for binding in plan['input_bindings']:
        _bound(binding)
    return output, plan, _binding(output/'plan.json')


def fit_barium(output):
    """Explicit new proposal fits only; never draw times/noise or score ADC bins."""
    output, plan, plan_binding = _open(output)
    measure = empirical.load_measure(W.ROOT, plan['ba_library'])
    parents = {row['parent_id']: row for row in measure['parents']}
    for index, observation in enumerate(plan['observations']):
        observed = observation['observation']; cases = [row for row in plan['new_fit_cases'] if row['observation_index'] == index]
        with np.load(_bound(observed['observed']), allow_pickle=False) as arrays:
            codes, times = arrays['codes'].copy(), arrays['times_ns'].copy()
        W.require(codes.dtype.kind in 'iu' and codes.shape == (34,81) and
            times.tolist() == observed['sample_time_from_trigger_ns'],
            'Use the original full signed ADC codes and relative sample clock, without baseline subtraction.')
        with response.ParentResponseReader(W.ROOT, plan['ba_library'], observation['native_response_identity'],
                                           observation['native_channels']) as reader:
            for case in cases:
                pid = case['library_parent_id']; path = W.safe_path(W.ROOT, case['model_ref'])
                basis = {'plan': plan_binding, 'parent_id': pid, 'source_library_binding': plan['ba_library']}
                if path.exists():
                    wrapper = W.read(path)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    progress = path.with_name('parent-'+str(pid)+'-progress.json')
                    model = onset.fit(reader, parents[pid], codes*digital._LSB_V, times,
                        trigger_time_ns=observed['trigger_time_ns'], onset_prior_bounds_ns=plan['guide_local_bounds_ns'],
                        observation_identity=observed, config=plan['fit_config'],
                        checkpoint=lambda state: W.write(progress, {'bindings': basis, 'state': state}))
                    wrapper = {'bindings': basis, 'model': model}
                    _new(path, wrapper)
                _model(wrapper, basis, parents[pid], observed, case['physical_family_interval_ns'],
                    config=plan['fit_config'], local_bounds=plan['guide_local_bounds_ns'])
    return assemble(output)


def assemble(output):
    """Bind all saved normalized kernels; return no physical guide intensity g."""
    output, plan, plan_binding = _open(output); kernels = deepcopy(plan['reused_kernels'])
    measure = empirical.load_measure(W.ROOT, plan['ba_library'])
    parents = {row['parent_id']: row for row in measure['parents']}
    for case in plan['new_fit_cases']:
        binding = _binding(W.safe_path(W.ROOT, case['model_ref'])); wrapper = _read(binding)
        observation = plan['observations'][case['observation_index']]['observation']; pid = case['library_parent_id']
        basis = {'plan': plan_binding, 'parent_id': pid, 'source_library_binding': plan['ba_library']}
        diagnostic = _model(wrapper, basis, parents[pid], observation, case['physical_family_interval_ns'],
            config=plan['fit_config'], local_bounds=plan['guide_local_bounds_ns'])
        kernels.append({key: case[key] for key in ('id','family_kind','family_id','library_parent_id','original_trigger_id')} |
            {'kernel': {'kind': KERNEL_KIND, 'document_kind': 'wrapped', 'proposal': binding},
             'numerical_diagnostic': diagnostic, 'new_fit': True})
    result = {'kind': INDEX_KIND, 'plan': plan_binding, 'target_population': plan['target_population'],
        'selected_original_trigger_ids': plan['selected_original_trigger_ids'], 'kernels': kernels,
        'declared_counts': plan['declared_counts'], 'parent_denominators': plan['parent_denominators'],
        'guide_intensity_policy': 'The separate importance declaration must explicitly provide expected_extra_count g; no g, physical intensity or sample count/seed is selected here.',
        'scope': SCOPE, 'new_onset_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0}
    path = output/'kernels.json'
    if path.exists():
        W.require(W.read(path) == result, 'Retain the completed kernel index and every bound q.')
    else:
        _new(path, result)
    return {'kind': INDEX_KIND, 'status': 'all_declared_kernels_bound', 'index': _binding(path),
        'kernel_count': len(kernels), 'declared_counts': plan['declared_counts']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('prepare','fit-barium','assemble'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--target-population', type=Path); parser.add_argument('--ba-library', type=Path)
    parser.add_argument('--co-arrival-plan', type=Path, action='append')
    parser.add_argument('--reused-family-id'); parser.add_argument('--fitted-family-id')
    parser.add_argument('--selected-original-id', type=int, action='append')
    parser.add_argument('--guide-lo-ns', type=float); parser.add_argument('--guide-hi-ns', type=float)
    args = parser.parse_args()
    result = (prepare(args.output, _binding(args.target_population), list(map(_binding,args.co_arrival_plan)),
        _binding(args.ba_library), reused_family_id=args.reused_family_id, fitted_family_id=args.fitted_family_id,
        selected_original_trigger_ids=args.selected_original_id, guide_local_bounds_ns=[args.guide_lo_ns,args.guide_hi_ns])
        if args.stage == 'prepare' else fit_barium(args.output) if args.stage == 'fit-barium' else assemble(args.output))
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
