"""Full-support complete-population importance proposals.

The primary scheme is Q=epsilon*P+(1-epsilon)*(P plus exactly one normalized
guide per anchor group). Disjoint marked-time group supports give dQ/dP =
epsilon+(1-epsilon)*product_k sum_points f_k(x)/lambda_p(x). See Last/Penrose,
Lectures on the Poisson Process (2017 preprint), Theorem4.4/Eq4.11 and Eq4.6,
https://stoch.math.kit.edu/img/Last/lastpenrose2017.pdf . Multivariate Mecke
also establishes normalization when every f_k integrates to one.

A separate explicit PPP scheme q=p+sum(g_k f_k) retains the finite-intensity
ratio log(dP/dQ)=G+sum log(p/q); Leskela2024 Theorem4.1/Eq4.1,
https://arxiv.org/html/2404.00294v2 . Its compensator is never used for Palm.
Both evaluate the unlabelled complete pattern and retain all zero marks.

Only explicit calls sample populations. No native, ADC score or noise is run.
An old already-scored baseline is not an eligible fresh PPP base draw here.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_empirical_parent_history as empirical
import gegi_inventory_population as inventory
import gegi_parent_population as population
import gegi_parent_onset_proposal as onset
import scenario_workflow as W

DECLARATION_KIND = 'gegi_inventory_population_palm_proposal_v1'
POISSON_DECLARATION_KIND = 'gegi_inventory_population_importance_proposal_v1'
PALM_SCHEME = 'fixed_anchor_palm_mixture_v1'
POISSON_SCHEME = 'prior_plus_poisson_guides_v1'
KIND = 'gegi_marked_population_importance_v1'
KERNEL_KIND = 'saved_complete_parent_onset_proposal'
SCOPE = ('A sampling proposal for the unchanged finite new-parent plus initial-inventory marked '
    'Poisson target. Mark space is source family, original complete-library mark, and absolute time. '
    'Every original 1/N mark, including zero deposits, remains in the prior baseline. The explicit '
    'scheme selects either a prior/Palm mixture or a separate Poisson-guide superposition. Density '
    'ratios always use the total unlabelled pattern, not generation labels. Finite support and pinned family '
    'clocks/activity/inventory are unchanged. No physical mixture is tuned, old score/noise is reused, '
    'population likelihood is integrated, or MCSE/coverage is inferred by this module.')


def _read(root, binding):
    return population._read(root, binding)


def _logsum(values):
    if not values:
        return None
    largest = max(values)
    return largest + math.log(math.fsum(math.exp(value - largest) for value in values))


def _sources(root):
    return {**inventory._producers(root), 'tools/gegi_inventory_population.py': W.sha(inventory.__file__),
        'tools/gegi_parent_onset_proposal.py': W.sha(onset.__file__), 'tools/' + Path(__file__).name: W.sha(__file__)}


class ImportanceModel:
    """Admitted p/q with original source measures and normalized saved kernels."""
    def __init__(self, root, declaration_binding):
        self.root = Path(root).resolve(); self.binding = deepcopy(declaration_binding)
        self.declaration = _read(self.root, declaration_binding)
        W.require(self.declaration.get('kind') in (DECLARATION_KIND, POISSON_DECLARATION_KIND),
                  'Declare a marked-population sampling proposal for an explicit unchanged target.')
        self.palm = self.declaration['kind'] == DECLARATION_KIND
        self.scheme = PALM_SCHEME if self.palm else POISSON_SCHEME
        target, parents, parent_public, stocks, stock_public, geometry = inventory._load_model(
            self.root, self.declaration['target_population'])
        self.target = target; self.parent_public = parent_public; self.stock_public = stock_public
        self.geometry = geometry; self.families = {}
        for identity, row in parents.items():
            self.families[('new_parent', identity)] = {'measure': row['measure'], 'spec': row['specification'],
                'interval': row['specification']['parent_birth_interval_ns'],
                'prior_integral': row['specification']['expected_parent_count']}
        for identity, row in stocks.items():
            self.families[('initial_inventory', identity)] = {'measure': row['measure'], 'spec': row['specification'],
                'interval': row['specification']['decay_interval_ns'], 'prior_integral': row['specification']['expected_deaths']}
        observation = _read(self.root, self.declaration['observation'])
        W.require(observation['kind'] == 'gegi_original_adc_union_observation_v1' and
            observation['status'] == 'available_original_adc_union', 'Bind the actual saved ADC observation guiding q; no truth-selected event inputs.')
        self.observation = observation
        events = {row['original_trigger_id']: row for row in observation['events']}
        specs = self.declaration['guides']
        W.require(type(specs) is list and len({row['id'] for row in specs}) == len(specs), 'Preserve explicitly named nonnegative guide intensities, including zero guides.')
        self.guides = []
        for spec in specs:
            key = (spec['family_kind'], spec['family_id']); pid = spec['library_parent_id']
            g = 0. if self.palm else spec['expected_extra_count']
            W.require(type(spec['id']) is str and spec['id'] and key in self.families and type(pid) is int and
                0 <= pid < self.families[key]['measure']['initial_parent_count'] and empirical._finite(g) and g >= 0.,
                'Guide family/mark must belong to the complete target, with a finite nonnegative expected extra count.')
            entry = self.families[key]; mark = entry['measure']['parents'][pid]
            W.require((not self.palm and g == 0.) or entry['prior_integral'] > 0.,
                'Guiding a zero-activity target source is unsupported; never replace its zero intensity by a small positive number.')
            W.require(not self.palm or 'expected_extra_count' not in spec,
                'A fixed-anchor Palm component has mixture mass, not a Poisson guide intensity.')
            kernel = spec['kernel']
            W.require(kernel['kind'] == KERNEL_KIND and kernel['document_kind'] in ('wrapped', 'descriptor'),
                'Use an explicitly typed saved normalized complete-parent onset kernel.')
            document = _read(self.root, kernel['proposal'])
            if kernel['document_kind'] == 'wrapped':
                model = document['model']
                W.require(document['bindings']['parent_id'] == pid and
                    document['bindings']['source_library_binding'] == entry['spec']['library'], 'The saved guide wrapper belongs to another family/library mark.')
            else:
                model = document
            onset.validate(model)
            physical = model['parent_identity']; identity = model['input_identity']; observed = model['observation_identity']
            W.require(physical['parent_id'] == pid and physical['source_parent_identity'] == mark['source_parent_identity'] and
                physical['record_source'] == mark['record_source'] and
                identity['source_library_binding'] == entry['spec']['library'] and
                identity['library_model_contract'] == entry['measure']['model_contract'] and
                identity['coordinate_transform'] == entry['measure']['coordinate_transform'] and
                model['prior']['measure'] == 'continuous_time_ns', 'Preserve the exact original mark, native geometry and normalized time-density units.')
            tid = observed['original_trigger_id']; event = events.get(tid)
            W.require(event is not None and observed['archive'] == observation['archive'] and
                observed['trigger_time_ns'] == event['trigger_time_ns'] and
                observed['original_archive_adc_sha256'] == event['original_archive_adc_sha256'] and
                observed['original_archive_record_sha256'] == event['original_archive_record_sha256'] and
                identity['observed_signed_int16_codes_sha256'] == event['original_archive_adc_sha256'],
                'A guide must retain its actual original ADC/window/clock identity, not observed-event truth.')
            shift = observed['trigger_time_ns']; bounds = [value + shift for value in model['prior']['bounds_ns']]
            W.require(entry['interval'][0] <= bounds[0] < bounds[1] <= entry['interval'][1],
                'The entire already-normalized guide support must lie inside the physical family interval; no clipping or re-normalization is allowed.')
            self.guides.append({'spec': deepcopy(spec), 'key': key, 'mark': pid, 'g': g, 'model': model,
                'shift': shift, 'absolute_bounds_ns': bounds, 'original_trigger_id': tid})
        self.groups = []; self.epsilon = None
        if self.palm:
            self.epsilon = self.declaration['epsilon']; group_specs = self.declaration['anchor_groups']
            W.require(empirical._finite(self.epsilon) and 0. < self.epsilon < 1. and type(group_specs) is list and
                [group['original_trigger_id'] for group in group_specs] == observation['selected_original_trigger_ids'] and
                len({group['id'] for group in group_specs}) == len(group_specs),
                'Declare one normalized guide group per complete original-ID group and an explicit positive prior-mixture floor.')
            by_id = {guide['spec']['id']: guide for guide in self.guides}
            for spec in group_specs:
                components = spec['components']
                W.require(type(components) is list and components and
                    len({row['guide_id'] for row in components}) == len(components) and all(
                    row['guide_id'] in by_id and empirical._finite(row['mass']) and row['mass'] >= 0. and
                    by_id[row['guide_id']]['original_trigger_id'] == spec['original_trigger_id'] for row in components),
                    'Each anchor needs explicitly normalized nonnegative complete-family guide masses tied to its original ADC.')
                total = math.fsum(row['mass'] for row in components)
                W.require(total > 0. and abs(total - 1.) <= 32 * np.finfo(float).eps,
                    'Declare normalized anchor-guide masses before sampling; no response/weight result may tune them.')
                self.groups.append({'spec': deepcopy(spec), 'declared_mass_sum': total,
                    'components': [{'guide': by_id[row['guide_id']], 'mass': row['mass'] / total,
                                    'declared_mass': row['mass']} for row in components]})
            for index, left in enumerate(self.groups):
                for right in self.groups[index + 1:]:
                    for a in left['components']:
                        for b in right['components']:
                            ga, gb = a['guide'], b['guide']
                            if a['mass'] and b['mass'] and ga['key'] == gb['key'] and ga['mark'] == gb['mark']:
                                aa, ab = ga['absolute_bounds_ns']; ba, bb = gb['absolute_bounds_ns']
                                W.require(ab <= ba or bb <= aa,
                                    'Unsupported Palm factorization: anchor groups overlap on the same marked-time support; distinct assignment cannot be replaced by a product.')
        self.G = math.fsum(guide['g'] for guide in self.guides)
        self.P = math.fsum(family['prior_integral'] for family in self.families.values())
        W.require(math.isfinite(self.G) and math.isfinite(self.P), 'Keep finite complete target/proposal intensity integrals without truncating a Poisson tail.')

    def intensities(self, family_kind, family_id, library_parent_id, time_absolute_ns):
        key = (family_kind, family_id); entry = self.families[key]; spec = entry['spec']; n = entry['measure']['initial_parent_count']
        W.require(type(library_parent_id) is int and 0 <= library_parent_id < n and empirical._finite(time_absolute_ns),
            'Use the original complete-library mark and absolute ns clock.')
        lo, hi = entry['interval']; p = None
        if lo <= time_absolute_ns < hi:
            if family_kind == 'new_parent' and population.source_rate_per_second(spec) > 0.:
                p = math.log(population.source_rate_per_second(spec)) + math.log(1e-9) - math.log(n)
            elif family_kind == 'initial_inventory':
                p = (math.log(spec['mean_initial_nuclei']) + math.log(spec['lambda_per_ns']) -
                    spec['lambda_per_ns'] * (time_absolute_ns - spec['initial_time_ns']) - math.log(n))
        values = [] if p is None else [p]
        for guide in self.guides:
            if guide['key'] == key and guide['mark'] == library_parent_id and guide['g'] > 0.:
                a, b = guide['absolute_bounds_ns']
                if a <= time_absolute_ns <= b:
                    density = onset.log_q(guide['model'], time_absolute_ns - guide['shift'])
                    W.require(math.isfinite(density), 'An in-support normalized guide density must be finite.')
                    values.append(math.log(guide['g']) + density)
        return {'log_prior_intensity_per_ns': p,
            'log_proposal_intensity_per_ns': None if self.palm else _logsum(values),
            'proposal_density_kind': 'not_a_Poisson_intensity_use_complete_pattern_Palm_density' if self.palm else POISSON_SCHEME}

    def expected_additions(self, key):
        if not self.palm:
            return math.fsum(guide['g'] for guide in self.guides if guide['key'] == key)
        return (1. - self.epsilon) * math.fsum(component['mass'] for group in self.groups
            for component in group['components'] if component['guide']['key'] == key)

    def summary(self):
        return {'kind': KIND, 'status': 'admitted_full_support_population_proposal', 'proposal': self.binding,
            'target_population': self.declaration['target_population'], 'observation': self.declaration['observation'],
            'proposal_scheme': self.scheme, 'prior_integrated_intensity': self.P,
            'guide_integrated_intensity': None if self.palm else self.G,
            'proposal_integrated_intensity': None if self.palm else self.P + self.G,
            'epsilon': self.epsilon,
            'anchor_groups': [{'id': group['spec']['id'], 'original_trigger_id': group['spec']['original_trigger_id'],
                'declared_mass_sum': group['declared_mass_sum'], 'components': [
                    {'guide_id': row['guide']['spec']['id'], 'mass': row['mass'], 'declared_mass': row['declared_mass']}
                    for row in group['components']]} for group in self.groups],
            'families': [{'family_kind': key[0], 'family_id': key[1], 'library': entry['spec']['library'],
                'initial_mark_count': entry['measure']['initial_parent_count'], 'prior_interval_ns': entry['interval'],
                'prior_integrated_intensity': entry['prior_integral']} for key, entry in self.families.items()],
            'guides': [{**guide['spec'], 'absolute_bounds_ns': guide['absolute_bounds_ns'],
                'normalization': 'One fixed original library mark times the complete saved normalized onset q per ns; original inner prior/log(p/q) is not the population physical target.'} for guide in self.guides],
            'log_weight_rule': '-log[epsilon+(1-epsilon)*product_k sum_all_points(f_k(x)/p_intensity(x))]' if self.palm else
                'G + sum_all_arrivals(log p_family,mark(t) - log q_total_family,mark(t))',
            'reference': 'Last/Penrose2017 Theorem4.4 Eq4.11 and Eq4.6 https://stoch.math.kit.edu/img/Last/lastpenrose2017.pdf' if self.palm else
                'Leskela2024 Theorem4.1 Eq4.1 https://arxiv.org/html/2404.00294v2',
            'source_sha256': _sources(self.root), 'new_population_draws': 0, 'new_native': 0,
            'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}


def admit(root, proposal_binding):
    return ImportanceModel(root, proposal_binding).summary()


def intensities(root, proposal_binding, family_kind, family_id, library_parent_id, time_absolute_ns):
    return ImportanceModel(root, proposal_binding).intensities(family_kind, family_id, library_parent_id, time_absolute_ns)


def _point(model, key, entry, time_field):
    family = model.families[key]; spec = family['spec']; pid = entry['library_parent_id']
    W.require(type(pid) is int and 0 <= pid < family['measure']['initial_parent_count'] and
        entry['library'] == spec['library'], 'Preserve every complete original mark/library in the unlabelled point pattern.')
    mark = family['measure']['parents'][pid]
    W.require(entry['source_parent_identity'] == mark['source_parent_identity'] and entry['record_source'] == mark['record_source'] and
        entry['deposition_status'] == mark['deposition_status'], 'Original zero/nonzero mark identity must not be selected or replaced.')
    return model.intensities(key[0], key[1], pid, entry[time_field])


def _complete_pattern(model, roster, parent, sampling):
    """Authenticate every prior/guide point; labels certify retention, not density."""
    base = _read(model.root, sampling['prior_roster'])
    base_parent = _read(model.root, base['new_parent_roster'])
    W.require(base['population_model'] == model.declaration['target_population'] and
        'importance_sampling' not in base and 'importance_sampling' not in base_parent,
        'The fresh baseline must be the complete unchanged prior draw, not a previously guided pattern.')
    expected = {}
    for entry in base_parent['parents']:
        expected[('prior', 'new_parent', entry['population_parent_id'])] = (('new_parent', entry['source_id']), entry['library_parent_id'], entry['parent_birth_absolute_ns'])
    for entry in base['initial_daughters']:
        expected[('prior', 'initial_inventory', entry['population_daughter_id'])] = (('initial_inventory', entry['inventory_id']), entry['library_parent_id'], entry['decay_absolute_ns'])
    guides = {guide['spec']['id']: guide for guide in model.guides}
    for binding in sampling['guide_draws']:
        generated = _read(model.root, binding); guide = guides[generated['guide_id']]
        W.require(generated['proposal'] == model.binding and generated['kernel'] == guide['spec']['kernel'] and
            generated['drawn_extra_count'] == len(generated['sample']['draws']), 'Preserve every guide draw and its exact normalized kernel.')
        for draw in generated['sample']['draws']:
            uid = ('guide', generated['guide_id'], draw['ordinal'])
            W.require(uid not in expected, 'A saved guide point must not be added twice.')
            expected[uid] = (guide['key'], guide['mark'], draw['onset_from_trigger_ns'] + guide['shift'])
    seen = set()
    for kind, entries, source, time_field, prior_field in (
        ('new_parent', parent['parents'], 'source_id', 'parent_birth_absolute_ns', 'original_population_parent_id'),
        ('initial_inventory', roster['initial_daughters'], 'inventory_id', 'decay_absolute_ns', 'original_population_daughter_id')):
        for entry in entries:
            origin = entry['importance_sampling_origin']
            uid = ('prior', kind, origin[prior_field]) if origin['component'] == 'prior' else ('guide', origin['guide_id'], origin['guide_draw_ordinal'])
            W.require(uid in expected and uid not in seen and expected[uid] == ((kind, entry[source]), entry['library_parent_id'], entry[time_field]),
                'Do not delete/duplicate any full prior or guide arrival, including zero-deposit marks, or alter its absolute clock.')
            seen.add(uid)
    W.require(seen == set(expected), 'Every original prior arrival and every added guide must remain in the complete pattern.')
    if model.palm:
        branch = _read(model.root, sampling['palm_branch'])
        W.require(branch['proposal'] == model.binding and branch['epsilon'] == model.epsilon and
            branch['branch'] in ('prior', 'one_guide_per_anchor') and
            len(sampling['anchor_guide_draws']) == (len(model.groups) if branch['branch'] == 'one_guide_per_anchor' else 0),
            'Keep the saved independent Palm branch and exactly one guide per declared anchor in its augmented branch.')
        if branch['branch'] == 'prior':
            W.require(not sampling['guide_draws'], 'The pure-prior branch cannot contain added guide points.')
        else:
            selected_ids = []
            for group, binding in zip(model.groups, sampling['anchor_guide_draws'], strict=True):
                chosen = _read(model.root, binding); index = chosen['selected_component_index']
                W.require(chosen['group_id'] == group['spec']['id'] and chosen['drawn_extra_count'] == 1 and
                    type(index) is int and 0 <= index < len(group['components']) and
                    chosen['guide_id'] == group['components'][index]['guide']['spec']['id'] and
                    chosen['selected_component_mass'] == group['components'][index]['mass'] and
                    len(chosen['sample']['draws']) == 1,
                    'Each augmented anchor must contain exactly one draw from its originally normalized family mixture.')
                selected_ids.append(chosen['guide_id'])
            W.require(sorted(selected_ids) == sorted(_read(model.root, binding)['guide_id'] for binding in sampling['guide_draws']),
                'The complete added pattern must equal the saved one-point-per-anchor draw, without extra or missing points.')


def weight(root, proposal_binding, roster_binding):
    """Saved unlabelled full-pattern RN derivative; no generation-label density."""
    root = Path(root).resolve(); model = ImportanceModel(root, proposal_binding)
    roster = _read(root, roster_binding); parent = _read(root, roster['new_parent_roster'])
    sampling = roster['importance_sampling']
    generation = _read(root, sampling['prior_generation_binding'])
    W.require(roster['kind'] == inventory.ROSTER_KIND and roster['population_model'] == model.declaration['target_population'] and
        sampling['proposal'] == proposal_binding and sampling['prior_generation']['proposal'] == proposal_binding and
        sampling['prior_generation']['origin'] == 'fresh_unselected_prior_draw_after_proposal_freeze' and
        not sampling['prior_generation']['external_prior_reuse'] and generation == sampling['prior_generation'],
        'Unsupported importance weight: the complete PPP base must be a recorded fresh unselected draw after this proposal was frozen.')
    W.require(parent['kind'] == population.ROSTER_KIND and parent['population_model'] == model.target['parent_population'],
        'Keep the separately bound full new-parent pattern under the unchanged target.')
    _complete_pattern(model, roster, parent, sampling)
    terms, rows = [], []
    for entry in parent['parents']:
        key = ('new_parent', entry['source_id']); values = _point(model, key, entry, 'parent_birth_absolute_ns')
        W.require(values['log_prior_intensity_per_ns'] is not None and (model.palm or values['log_proposal_intensity_per_ns'] is not None),
            'A proposal point outside positive target support is unsupported; do not replace zero by epsilon.')
        term = None if model.palm else values['log_prior_intensity_per_ns'] - values['log_proposal_intensity_per_ns']
        if term is not None: terms.append(term)
        rows.append({'family_kind': key[0], 'family_id': key[1], 'library_parent_id': entry['library_parent_id'],
            'time_absolute_ns': entry['parent_birth_absolute_ns'], 'deposition_status': entry['deposition_status'],
            **values, 'log_prior_over_total_proposal': term})
    for entry in roster['initial_daughters']:
        key = ('initial_inventory', entry['inventory_id']); values = _point(model, key, entry, 'decay_absolute_ns')
        W.require(values['log_prior_intensity_per_ns'] is not None and (model.palm or values['log_proposal_intensity_per_ns'] is not None),
            'Initial-stock proposal deaths must retain their positive original intensity support.')
        term = None if model.palm else values['log_prior_intensity_per_ns'] - values['log_proposal_intensity_per_ns']
        if term is not None: terms.append(term)
        rows.append({'family_kind': key[0], 'family_id': key[1], 'library_parent_id': entry['library_parent_id'],
            'time_absolute_ns': entry['decay_absolute_ns'], 'deposition_status': entry['deposition_status'],
            **values, 'log_prior_over_total_proposal': term})
    ratios = []; augmented = []
    if model.palm:
        for group in model.groups:
            contributions = []
            for component in group['components']:
                guide, mass = component['guide'], component['mass']
                if not mass: continue
                for point in rows:
                    if (point['family_kind'], point['family_id']) == guide['key'] and point['library_parent_id'] == guide['mark']:
                        time = point['time_absolute_ns']; lo, hi = guide['absolute_bounds_ns']
                        if lo <= time <= hi:
                            contributions.append(math.log(mass) + onset.log_q(guide['model'], time - guide['shift']) - point['log_prior_intensity_per_ns'])
            log_r = _logsum(contributions)
            ratios.append({'group_id': group['spec']['id'], 'original_trigger_id': group['spec']['original_trigger_id'],
                'log_R': log_r, 'point_kernel_contributions': len(contributions)})
            augmented.append(log_r)
        log_augmented = math.fsum(augmented) if all(value is not None for value in augmented) else None
        log_q_over_p = _logsum([math.log(model.epsilon), *([] if log_augmented is None else
            [math.log1p(-model.epsilon) + log_augmented])])
        log_weight = -log_q_over_p
    else:
        log_weight = math.fsum([model.G, *terms])
    return {'kind': KIND + '_weight', 'status': 'completed_unlabelled_palm_mixture_density_ratio' if model.palm else 'completed_unlabelled_poisson_density_ratio',
        'proposal_scheme': model.scheme,
        'proposal': proposal_binding, 'target_population': model.declaration['target_population'], 'population_roster': roster_binding,
        'log_importance_weight': log_weight, 'guide_compensator': None if model.palm else model.G,
        'sum_log_point_intensity_ratios': None if model.palm else math.fsum(terms), 'arrival_count': len(rows),
        'zero_deposit_arrival_count': sum(row['deposition_status'] == 'zero_deposit' for row in rows),
        'prior_integrated_intensity': model.P, 'proposal_integrated_intensity': None if model.palm else model.P + model.G,
        'palm_epsilon': model.epsilon, 'log_maximum_importance_weight': -math.log(model.epsilon) if model.palm else None,
        'palm_group_density_ratios': ratios, 'rows': rows,
        'generation_labels_used_in_density': False, 'numerical_error': {'status': 'unavailable',
            'reason': 'One complete population density ratio is not an independent-replication error or coverage estimate.'},
        'source_sha256': _sources(root), 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}


def _new(path, value):
    if path.exists():
        W.require(W.read(path) == value, 'Preserve a different existing proposal/population checkpoint.')
    else:
        W.write(path, value)


def _palm_branch(model, output, seed):
    path = output / 'palm-branch.json'
    if path.exists():
        value = W.read(path)
        W.require(value['proposal'] == model.binding and value['seed'] == seed and value['epsilon'] == model.epsilon,
            'Saved Palm branch belongs to another fixed prior-mixture proposal.')
        return value
    rng = np.random.Generator(np.random.PCG64([seed, 0x50414C4D, 0])); before = deepcopy(rng.bit_generator.state)
    uniform = float(rng.random())
    value = {'kind': KIND + '_palm_branch', 'proposal': model.binding, 'seed': seed, 'epsilon': model.epsilon,
        'branch': 'prior' if uniform < model.epsilon else 'one_guide_per_anchor', 'branch_uniform': uniform,
        'rng_state_before': before, 'rng_state_after': deepcopy(rng.bit_generator.state)}
    _new(path, value)
    return value


def _palm_guides(model, output, seed, branch):
    generated, bindings = {}, []
    if branch['branch'] == 'prior':
        return generated, bindings
    W.require(branch['branch'] == 'one_guide_per_anchor', 'Keep the original declared Palm mixture branch.')
    folder = output / 'anchor-guides'; folder.mkdir(exist_ok=True)
    for index, group in enumerate(model.groups):
        path = folder / (str(index) + '.json')
        if path.exists():
            value = W.read(path)
            W.require(value['proposal'] == model.binding and value['group_id'] == group['spec']['id'] and
                value['frozen_group_sha256'] == W.digest(group['spec']), 'Saved fixed-anchor guide belongs to another normalized group.')
        else:
            rng = np.random.Generator(np.random.PCG64([seed, index, 0x50414C4D, 1])); before = deepcopy(rng.bit_generator.state)
            selected = int(rng.choice(len(group['components']), p=np.asarray([row['mass'] for row in group['components']])))
            component = group['components'][selected]; guide = component['guide']
            time_seed = int(np.random.SeedSequence([seed, index, 0x50414C4D, 2]).generate_state(1, dtype=np.uint64)[0])
            value = {'kind': KIND + '_fixed_anchor_guide_draw', 'proposal': model.binding, 'group_id': group['spec']['id'],
                'original_trigger_id': group['spec']['original_trigger_id'], 'frozen_group_sha256': W.digest(group['spec']),
                'selected_component_index': selected, 'selected_component_mass': component['mass'],
                'guide_id': guide['spec']['id'], 'kernel': guide['spec']['kernel'], 'drawn_extra_count': 1,
                'time_seed': time_seed, 'sample': onset.sample(guide['model'], count=1, seed=time_seed),
                'mixture_rng_state_before': before, 'mixture_rng_state_after': deepcopy(rng.bit_generator.state),
                'sampling_scheme': PALM_SCHEME}
            _new(path, value)
        W.require(value['guide_id'] not in generated, 'Distinct marked-support groups cannot select the same guide kernel.')
        generated[value['guide_id']] = value; bindings.append(population._binding(model.root, path))
    return generated, bindings


def sample(root, proposal_binding, output, *, seed, prior_roster_binding=None):
    """Explicit fresh p-process with the independently selected declared scheme.

    Only the same execution's pre-score checkpoints are resumable. A baseline
    seen before proposal selection is not silently treated as a fresh PPP draw.
    """
    root = Path(root).resolve(); output = Path(output).resolve()
    if prior_roster_binding is not None:
        return {'kind': KIND, 'status': 'unsupported_prior_reuse_importance_weight',
            'reason': 'No original unselected-before-proposal/independence identity has been supplied. Conditioning on a fixed or already-scored baseline is not the complete declared Q law.',
            'prior_roster': deepcopy(prior_roster_binding), 'new_population_draws': 0, 'new_noise': 0, 'new_scores': 0}
    W.require(output.is_relative_to(root / '.local') and type(seed) is int and 0 <= seed < 2**64,
        'Declare a new local proposal execution and its original uint64 seed.')
    model = ImportanceModel(root, proposal_binding); output.mkdir(parents=True, exist_ok=True)
    execution = {'kind': KIND + '_execution', 'proposal': proposal_binding, 'seed': seed,
        'target_population': model.declaration['target_population'], 'origin': 'fresh_unselected_prior_draw_after_proposal_freeze',
        'external_prior_reuse': False, 'source_sha256': _sources(root)}
    execution_path = output / 'execution.json'
    if execution_path.exists():
        W.require(W.read(execution_path) == execution, 'This prior checkpoint belongs to a different frozen proposal/seed/producer; do not repurpose it.')
    else:
        _new(execution_path, execution)
    if (output / 'COMPLETE.json').exists():
        saved = W.read(output / 'COMPLETE.json'); W.require(saved['proposal'] == proposal_binding, 'Preserve the completed proposal draw.')
        return saved
    branch = _palm_branch(model, output, seed) if model.palm else None
    base = inventory.sample_population(root, model.declaration['target_population'], output / 'prior', seed=seed)
    base_binding = population._binding(root, output / 'prior/roster.json')
    base_parent = _read(root, base['new_parent_roster']); parents = deepcopy(base_parent['parents']); daughters = deepcopy(base['initial_daughters'])
    for entry in parents:
        entry['importance_sampling_origin'] = {'component': 'prior', 'prior_roster': base_binding,
            'original_population_parent_id': entry['population_parent_id'], 'original_source_draw_ordinal': entry['source_draw_ordinal']}
    for entry in daughters:
        entry['importance_sampling_origin'] = {'component': 'prior', 'prior_roster': base_binding,
            'original_population_daughter_id': entry['population_daughter_id'], 'original_inventory_draw_ordinal': entry['inventory_draw_ordinal']}
    parent_next = {row['source_id']: row['drawn_initial_parents'] for row in base_parent['source_counts']}
    stock_next = {row['inventory_id']: row['drawn_initial_daughter_deaths'] for row in base['inventory_counts']}
    palm_generated, anchor_draw_bindings = _palm_guides(model, output, seed, branch) if model.palm else ({}, [])
    palm_bindings = {_read(root, binding)['guide_id']: binding for binding in anchor_draw_bindings}
    guide_receipts = []; folder = output / 'guides'
    if not model.palm: folder.mkdir(exist_ok=True)
    for index, guide in enumerate(model.guides):
        path = folder / (str(index) + '.json')
        if model.palm:
            if guide['spec']['id'] not in palm_generated:
                continue
            generated = palm_generated[guide['spec']['id']]
        elif path.exists():
            generated = W.read(path)
            W.require(generated['proposal'] == proposal_binding and generated['guide_id'] == guide['spec']['id'], 'Saved Poisson guide belongs to another frozen proposal.')
        else:
            rng = np.random.Generator(np.random.PCG64([seed, index, 0x47554944, 0])); before = deepcopy(rng.bit_generator.state)
            count = int(rng.poisson(guide['g']))
            time_seed = int(np.random.SeedSequence([seed, index, 0x47554944, 1]).generate_state(1, dtype=np.uint64)[0])
            drawn = onset.sample(guide['model'], count=count, seed=time_seed) if count else {'count': 0, 'seed': time_seed, 'draws': []}
            generated = {'kind': KIND + '_guide_draw', 'proposal': proposal_binding, 'guide_id': guide['spec']['id'],
                'expected_extra_count': guide['g'], 'drawn_extra_count': count, 'kernel': guide['spec']['kernel'],
                'poisson_rng_state_before': before, 'poisson_rng_state_after': deepcopy(rng.bit_generator.state),
                'time_seed': time_seed, 'sample': drawn}
            _new(path, generated)
        W.require((model.palm or generated['expected_extra_count'] == guide['g']) and generated['kernel'] == guide['spec']['kernel'] and
            type(generated['drawn_extra_count']) is int and generated['drawn_extra_count'] >= 0 and
            generated['drawn_extra_count'] == generated['sample']['count'] == len(generated['sample']['draws']),
            'Keep every saved Poisson guide count/kernel and all original draw slots.')
        guide_receipts.append(palm_bindings[guide['spec']['id']] if model.palm else population._binding(root, path))
        family = model.families[guide['key']]; mark = family['measure']['parents'][guide['mark']]; spec = family['spec']
        for point in generated['sample']['draws']:
            time = point['onset_from_trigger_ns'] + guide['shift']
            W.require(family['interval'][0] <= time < family['interval'][1], 'A guide draw must remain in positive physical support without clipping/redrawing.')
            origin = {'component': 'guide', 'guide_id': guide['spec']['id'], 'guide_draw_ordinal': point['ordinal'],
                'guide_stream': guide_receipts[-1], 'density_rule': 'Generation label is not used in p/q; evaluate all overlapping guide kernels.'}
            if guide['key'][0] == 'new_parent':
                sid = guide['key'][1]; ordinal = parent_next[sid]; parent_next[sid] += 1
                parents.append({'source_id': sid, 'source_draw_ordinal': ordinal, 'library': spec['library'],
                    'library_parent_id': guide['mark'], 'source_parent_identity': mark['source_parent_identity'],
                    'record_source': mark['record_source'], 'parent_birth_absolute_ns': time,
                    'parent_birth_definition': spec['parent_birth_definition'], 'library_parent_mass': mark['prior_mass'],
                    'log_library_parent_mass': mark['log_prior_mass'], 'deposition_status': mark['deposition_status'], 'importance_sampling_origin': origin})
            else:
                sid = guide['key'][1]; ordinal = stock_next[sid]; stock_next[sid] += 1
                daughters.append({'inventory_id': sid, 'inventory_draw_ordinal': ordinal, 'origin': 'initial_daughter_inventory',
                    'new_parent_decay_id': None, 'library': spec['library'], 'library_parent_id': guide['mark'],
                    'source_parent_identity': mark['source_parent_identity'], 'record_source': mark['record_source'],
                    'original_inventory_identity': mark['original_inventory_identity'], 'decay_absolute_ns': time,
                    'initial_time_ns': spec['initial_time_ns'], 'library_decay_mark_mass': mark['prior_mass'],
                    'log_library_decay_mark_mass': mark['log_prior_mass'], 'deposition_status': mark['deposition_status'],
                    'time_rule': 'Initial inventory decay mark at the drawn death time; no second lifetime.', 'importance_sampling_origin': origin})
    parents.sort(key=lambda row: (row['parent_birth_absolute_ns'], row['source_id'], row['source_draw_ordinal']))
    daughters.sort(key=lambda row: (row['decay_absolute_ns'], row['inventory_id'], row['inventory_draw_ordinal']))
    for index, entry in enumerate(parents): entry['population_parent_id'] = index
    for index, entry in enumerate(daughters): entry['population_daughter_id'] = index
    provenance = {'proposal': proposal_binding, 'prior_roster': base_binding, 'prior_generation': execution,
        'prior_generation_binding': population._binding(root, execution_path),
        'guide_draws': guide_receipts, 'base_parent_source_counts': base_parent['source_counts'],
        'base_inventory_counts': base['inventory_counts'], 'proposal_scheme': model.scheme,
        'palm_branch': population._binding(root, output / 'palm-branch.json') if model.palm else None,
        'anchor_guide_draws': anchor_draw_bindings,
        'law': 'Q=epsilon*P+(1-epsilon)*(P plus one independent normalized guide per disjoint marked-support group); evaluate complete unlabelled Palm density.' if model.palm else
            'Unlabelled independent superposition q=p+sum(g*f), with all original complete marks retained.'}
    parent = deepcopy(base_parent); parent['parents'] = parents; parent['importance_sampling'] = provenance
    parent['source_counts'] = [{'source_id': spec['id'], 'expected_parent_count': spec['expected_parent_count'],
        'proposal_expected_parent_count': spec['expected_parent_count'] + model.expected_additions(('new_parent', spec['id'])),
        'drawn_initial_parents': parent_next[spec['id']], 'zero_deposit_parents': sum(e['source_id'] == spec['id'] and e['deposition_status'] == 'zero_deposit' for e in parents),
        'nonzero_deposit_parents': sum(e['source_id'] == spec['id'] and e['deposition_status'] != 'zero_deposit' for e in parents)} for spec in model.parent_public]
    parent['counts'] = {'drawn_initial_parents': len(parents), 'zero_deposit_parents': sum(e['deposition_status'] == 'zero_deposit' for e in parents),
        'nonzero_deposit_parents': sum(e['deposition_status'] != 'zero_deposit' for e in parents)}
    parent['source_sha256'] = _sources(root)
    parent_path = output / 'new-parent-roster.json'; _new(parent_path, parent)
    roster = deepcopy(base); roster['new_parent_roster'] = population._binding(root, parent_path); roster['initial_daughters'] = daughters
    roster['importance_sampling'] = provenance
    roster['inventory_counts'] = [{'inventory_id': spec['id'], 'expected_deaths': spec['expected_deaths'],
        'proposal_expected_deaths': spec['expected_deaths'] + model.expected_additions(('initial_inventory', spec['id'])),
        'drawn_initial_daughter_deaths': stock_next[spec['id']], 'zero_deposit_deaths': sum(e['inventory_id'] == spec['id'] and e['deposition_status'] == 'zero_deposit' for e in daughters),
        'nonzero_deposit_deaths': sum(e['inventory_id'] == spec['id'] and e['deposition_status'] != 'zero_deposit' for e in daughters)} for spec in model.stock_public]
    roster['counts'] = {'new_source_parent_decays': len(parents), 'initial_daughter_deaths': len(daughters),
        'initial_daughter_zero_deposits': sum(e['deposition_status'] == 'zero_deposit' for e in daughters),
        'initial_daughter_nonzero_deposits': sum(e['deposition_status'] != 'zero_deposit' for e in daughters)}
    roster['source_sha256'] = _sources(root)
    roster_path = output / 'roster.json'; _new(roster_path, roster)
    weighted = weight(root, proposal_binding, population._binding(root, roster_path)); _new(output / 'importance.json', weighted)
    completed = {'kind': KIND, 'status': 'completed_fresh_prior_palm_mixture_draw' if model.palm else 'completed_fresh_prior_plus_poisson_guides_draw',
        'proposal_scheme': model.scheme, 'proposal': proposal_binding,
        'target_population': model.declaration['target_population'], 'population_roster': population._binding(root, roster_path),
        'new_parent_roster': population._binding(root, parent_path), 'weight': population._binding(root, output / 'importance.json'),
        'counts': roster['counts'], 'log_importance_weight': weighted['log_importance_weight'],
        'guide_integrated_intensity': None if model.palm else model.G, 'palm_epsilon': model.epsilon,
        'palm_branch': provenance['palm_branch'], 'anchor_guide_draws': anchor_draw_bindings,
        'prior_roster': base_binding, 'guide_draws': guide_receipts,
        'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'source_sha256': _sources(root), 'scope': SCOPE}
    _new(output / 'COMPLETE.json', completed)
    return completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('admit', 'sample', 'weight'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--proposal', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int); parser.add_argument('--roster', type=Path)
    args = parser.parse_args(); root = args.root.resolve(); proposal = population._binding(root, args.proposal)
    if args.stage == 'sample':
        value = sample(root, proposal, args.output, seed=args.seed)
    else:
        value = admit(root, proposal) if args.stage == 'admit' else weight(root, proposal, population._binding(root, args.roster))
        W.require(args.output.resolve().is_relative_to(root / '.local') and not args.output.exists(), 'Save new importance metadata without replacing original science.')
        W.write(args.output, value)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'counts', 'log_importance_weight', 'guide_integrated_intensity', 'new_noise', 'new_scores') if key in value}, allow_nan=False))


if __name__ == '__main__':
    main()
