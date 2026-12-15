"""Initial Ba137m inventory deaths plus new complete Cs/Co parent populations.

The initial Poisson stock is marginalized, not sampled twice. In a finite
post-initialization interval its deaths are a nonhomogeneous Poisson process
with intensity Nbar*lambda*exp(-lambda*t). Complete daughter decay marks are
drawn from an independently declared full initial-daughter library. New Cs
parents keep their own full delayed daughters and are never counted as stock.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import math
from pathlib import Path

import numpy as np

import gegi_empirical_parent_history as empirical
import gegi_parent_history_response as family
import gegi_parent_population as population
import gegi_cascade_physics_identity as cascade
import scenario_workflow as W

DECLARATION_KIND = 'gegi_initial_inventory_and_parent_population_model_v1'
ROSTER_KIND = 'gegi_saved_inventory_and_parent_population_roster_v1'
KIND = 'gegi_inventory_and_parent_population_response_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_inventory_and_parent_population_adc_target_v1'
DAUGHTER_FAMILY = 'initial_Ba137m_inventory_decay'
CLOCK = population.CLOCK
SCOPE = ('Declared initial Poisson Ba137m stock at t0, followed by its finite-window exponential '
    'deaths, separately from new full Cs/Co parent-decay populations. The original pinned nuclear '
    'contract supplies Nbar, lambda, feeding, activity and position. Initial stock count is '
    'marginalized; only its deaths in the declared window are drawn. Complete daughter-library '
    'marks include every zero and nonzero root; their internal isomer lifetime is not sampled again. '
    'New Cs parents retain all their own delayed daughters, and cannot start before the stock '
    'initialization time. Finite death/birth windows still omit undeclared histories; initial '
    'secular nuclear inventory does not establish steady electronic history or a complete stationary '
    'acquisition. All families share one absolute clock and one total native/linear-readout mean '
    'before a common residual state, noise, ADC and selector. Missing response in any family leaves '
    'the whole population unknown. No single-parent/startup normalization is reused for this new '
    'target; nonlinear inter-family carrier effects, source accuracy and coverage are not established.')


def _inventory_math(root):
    path = root / 'transport/gegi_source_inventory.py'
    spec = importlib.util.spec_from_file_location('_gegi_bound_inventory_population_math', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def _read(root, binding):
    return population._read(root, binding)


def _producers(root):
    return {**population._producers(), 'tools/gegi_parent_population.py': W.sha(population.__file__),
        'transport/gegi_source_inventory.py': W.sha(root / 'transport/gegi_source_inventory.py'),
        'tools/' + Path(__file__).name: W.sha(__file__)}


def _physics_identity(root, physics, *, cascade_identity, expected_cascade_identity=None):
    """Admit cascade settings and compare the unchanged five-field representation.

    Complete macro evidence and source-family nuclear/time policy remain in
    the bound library and public stock descriptor; they are not rewritten as
    another source law merely to compare common detector transport settings.
    """
    comparison = cascade.require_known(cascade_identity)
    W.require(expected_cascade_identity is None or comparison == cascade.require_known(expected_cascade_identity),
        'Initial-daughter and parent libraries have different gamma angular-correlation/spin-limit physics.')
    # Keep the established five-field geometry representation. The independently
    # derived cascade comparison above admits/rejects without changing old rosters.
    fields = ('em', 'hadronic', 'optical', 'default_production_cut_mm', 'sensitive_production_cut_mm')
    if physics.get('kind') != 'bound_original_transport_macro_physics_v1':
        W.require(all(key in physics for key in fields), 'Common transport physics has no complete explicit recorded settings.')
        return {key: deepcopy(physics[key]) for key in fields}
    macro = physics['macro']; path = W.safe_path(root, macro['ref'])
    W.require(W.sha(path) == macro['sha256'], 'The complete original daughter transport macro changed.')
    actual = [line.strip() for line in path.read_text(encoding='utf-8-sig').splitlines() if
        line.strip().startswith(('/RMG/Processes/', '/process/had/rdm/'))]
    W.require(actual == physics['commands'], 'Keep every original physical/nuclear/time-policy macro command; no unrecorded command may be ignored.')
    def tokens(command):
        matches = [line.split()[1:] for line in actual if line.split()[0] == command]
        W.require(len(matches) == 1, 'A shared physical setting needs one explicit unambiguous original command: ' + command)
        return matches[0]
    em = tokens('/RMG/Processes/LowEnergyEMPhysics'); hadronic = tokens('/RMG/Processes/HadronicPhysics')
    optical = tokens('/RMG/Processes/OpticalPhysics')
    default = tokens('/RMG/Processes/DefaultProductionCut'); sensitive = tokens('/RMG/Processes/SensitiveProductionCut')
    W.require(len(em) == len(hadronic) == len(optical) == 1 and optical[0] in ('true', 'false') and
        len(default) == len(sensitive) == 2 and default[1] == sensitive[1] == 'mm',
        'Use explicitly recorded transport names/booleans and production-cut units; do not guess a compatible physics law.')
    return {'em': em[0], 'hadronic': hadronic[0], 'optical': optical[0] == 'true',
        'default_production_cut_mm': float(default[0]), 'sensitive_production_cut_mm': float(sensitive[0])}


def _geometry(root, measure, *, cascade_identity, expected_cascade_identity):
    provenance = measure['provenance']
    return {'model_contract': measure['model_contract'], 'coordinate_transform': measure['coordinate_transform'],
        'geometry_gdml_sha256': provenance['transport_inputs']['geometry.gdml']['sha256'],
        'physics': _physics_identity(root, provenance['physics'], cascade_identity=cascade_identity,
            expected_cascade_identity=expected_cascade_identity), 'material_tables': provenance['material_tables']}


def _load_model(root, binding):
    declaration = _read(root, binding)
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('clock') == CLOCK,
        'Declare initial inventory and new full-parent processes as distinct source families on the absolute clock.')
    _, parent_sources, parent_public, geometry = population._load_model(root, declaration['parent_population'])
    geometry = deepcopy(geometry)
    parent_cascade = next(iter(parent_sources.values()))['cascade_gamma_physics_identity']
    geometry['physics'] = _physics_identity(root, geometry['physics'], cascade_identity=parent_cascade)
    W.require(all(source['measure']['source_contract']['id'] in ('cs137_point_decay_v1', 'co60_point_decay_v1', empirical.PHOTON_SOURCE)
        for source in parent_sources.values()), 'Use new-Cs/Co or explicitly typed external photons; initial daughter libraries cannot enter that origin process.')
    specifications = declaration['inventories']
    W.require(type(specifications) is list and specifications and
        len({row['id'] for row in specifications}) == len(specifications) and
        len({row['associated_cs_source_id'] for row in specifications}) == len(specifications),
        'Use one distinct initial stock per associated physical Cs source; repeated stock models would double count it.')
    inventory_math = _inventory_math(root); loaded, public = {}, []
    for spec in specifications:
        W.require(type(spec['id']) is str and spec['id'] and spec['id'] not in parent_sources and
            spec['associated_cs_source_id'] in parent_sources,
            'Initial daughter source IDs must be separate and explicitly associated with their new-Cs source.')
        library = _read(root, spec['library']); measure = empirical.load_measure(root, spec['library'])
        W.require(library.get('source_family') == DAUGHTER_FAMILY and
            library['source_contract']['id'] == 'ba137m_initial_inventory_v1' and
            library['source_contract']['pdg'] == 1000561371 and
            library['initial_daughter_count'] == library['initial_parent_count'] == measure['initial_parent_count'],
            'Use the independently declared complete initial-Ba daughter-decay library, not new-Cs histories or selected events.')
        contract = library['inventory_contract']; parameters = contract['parameters']
        W.require(contract['kind'] == inventory_math.KIND and contract['policy'] == inventory_math.POLICY and
            contract['parameters_sha256'] == inventory_math.digest(parameters) and
            library['inventory_contract_sha256'] == inventory_math.digest(contract) and
            contract == inventory_math.contract(parameters, contract['cs137_activity_Bq'], contract['position_global_mm']),
            'Keep the exact saved pinned inventory mathematics, nuclear parameters, original activity and position.')
        cs = parent_sources[spec['associated_cs_source_id']]['specification']
        t0 = spec['initial_time_ns']; interval = spec['decay_interval_ns']
        W.require(empirical._finite(t0) and type(interval) is list and len(interval) == 2 and
            all(empirical._finite(value) for value in interval) and t0 <= interval[0] < interval[1] and
            cs['source_contract']['id'] == 'cs137_point_decay_v1' and
            cs['activity_Bq'] == contract['cs137_activity_Bq'] and
            cs['source_position_global_mm'] == contract['position_global_mm'] == measure['source_contract']['position_global_mm'] and
            cs['parent_birth_interval_ns'][0] >= t0,
            'Preserve the Cs source rate/position and start new Cs parents at or after t0, without duplicating pre-t0 families in the initial stock.')
        stock_cascade = cascade.from_library(root, library)
        W.require(_geometry(root, measure, cascade_identity=stock_cascade, expected_cascade_identity=parent_cascade) == geometry,
            'Initial daughter and new-parent libraries must share the exact original detector/material/transport geometry and physics.')
        rate, nbar = parameters['lambda_per_ns'], contract['mean_initial_nuclei']
        lo, hi = interval[0] - t0, interval[1] - t0
        W.require(empirical._finite(rate) and rate > 0. and empirical._finite(nbar) and nbar > 0. and
            rate == 1. / parameters['mean_lifetime_ns'], 'Keep positive pinned inventory lifetime and mean initial population.')
        window_fraction = -math.expm1(-rate * (hi - lo))
        log_mean = math.log(nbar) - rate * lo + math.log(window_fraction)
        expected = inventory_math.expected_initial_decays(contract, hi) if lo == 0. else math.exp(log_mean)
        W.require(math.isfinite(expected) and expected > 0.,
            'The positive inventory Poisson mean is outside representable numerical range; never silently coerce it to zero or truncate it.')
        row = {**deepcopy(spec), 'library_id': measure['library_id'], 'source_family': DAUGHTER_FAMILY,
            'source_contract': deepcopy(measure['source_contract']), 'temporal_contract': deepcopy(measure['temporal_contract']),
            'inventory_contract': deepcopy(contract), 'inventory_contract_sha256': library['inventory_contract_sha256'],
            'initial_daughter_count': measure['initial_parent_count'], 'source_position_global_mm': contract['position_global_mm'],
            'relative_decay_interval_ns': [lo, hi], 'lambda_per_ns': rate, 'mean_initial_nuclei': nbar,
            'expected_deaths': expected, 'log_expected_deaths': log_mean,
            'mean_formula': 'Nbar*exp(-lambda*lo)*[-expm1(-lambda*(hi-lo))], lo/hi relative to t0 in ns.',
            'initial_population_count': 'Poisson initial stock marginalized, not separately sampled or supplied as a count bound.',
            'new_parent_policy': contract['new_parent_policy'], 'library_census': measure['census']}
        row['transport_physics_provenance'] = deepcopy(measure['provenance']['physics'])
        loaded[spec['id']] = {'specification': row, 'measure': measure}; public.append(row)
    return declaration, parent_sources, parent_public, loaded, public, geometry


def admit(root, declaration_binding):
    """Admit only stored inputs and the exact finite-window model; no draws."""
    root = Path(root).resolve()
    declaration, parents, parent_public, _, inventories, geometry = _load_model(root, declaration_binding)
    return {'kind': DECLARATION_KIND, 'status': 'admitted_initial_inventory_and_parent_model',
        'declaration': deepcopy(declaration_binding), 'parent_population': declaration['parent_population'],
        'new_parent_sources': parent_public, 'inventories': inventories, 'shared_geometry': geometry,
        'cascade_gamma_physics_identity': cascade.require_known(next(iter(parents.values()))['cascade_gamma_physics_identity']),
        'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}


def sample_population(root, declaration_binding, output, *, seed, new_parent_roster_binding=None):
    """Explicitly save a new-parent roster and a distinct joint inventory roster."""
    root = Path(root).resolve(); output = Path(output).resolve()
    W.require(output.is_relative_to(root / '.local') and type(seed) is int and 0 <= seed < 2**64,
        'Use a new local roster root and the originally declared uint64 joint population seed.')
    declaration, _, _, loaded, inventories, geometry = _load_model(root, declaration_binding)
    destination = output / 'roster.json'
    if destination.exists():
        saved = W.read(destination)
        W.require(saved['population_model'] == declaration_binding and saved['seed'] == seed and
            (new_parent_roster_binding is None or saved['new_parent_roster'] == new_parent_roster_binding),
            'Preserve the original completed joint roster rather than redrawing another count/time/mark.')
        _read(root, saved['new_parent_roster']); return saved
    output.mkdir(parents=True, exist_ok=True)
    drew_parent = False
    if new_parent_roster_binding is None:
        parent_path = output / 'new-parent-roster.json'
        if parent_path.exists():
            parent_roster = W.read(parent_path)
            W.require(parent_roster['population_model'] == declaration['parent_population'] and parent_roster['seed'] == seed,
                'The saved standalone parent roster belongs to a different model or seed; do not reuse startup results under another declaration.')
        else:
            parent_roster = population.sample_population(root, declaration['parent_population'], seed=seed)
            W.write(parent_path, parent_roster); drew_parent = True
        new_parent_roster_binding = population._binding(root, parent_path)
    else:
        parent_roster = _read(root, new_parent_roster_binding)
    W.require(parent_roster['kind'] == population.ROSTER_KIND and
        parent_roster['population_model'] == declaration['parent_population'],
        'Explicit parent-roster reuse requires exactly the same bound parent model, not merely a matching activity label.')
    daughters, counts = [], []
    for index, inventory in enumerate(inventories):
        rng = np.random.Generator(np.random.PCG64([seed, index, 0x494E5654])); before = deepcopy(rng.bit_generator.state)
        count = int(rng.poisson(inventory['expected_deaths']))
        measure = loaded[inventory['id']]['measure']; n = measure['initial_parent_count']
        absolute_lo, absolute_hi = inventory['decay_interval_ns']; rate = inventory['lambda_per_ns']
        fraction = -math.expm1(-rate * (absolute_hi - absolute_lo)); zero = 0
        for ordinal in range(count):
            pid = int(rng.integers(0, n)); uniform = float(rng.random())
            death = absolute_lo - math.log1p(-uniform * fraction) / rate
            W.require(absolute_lo <= death < absolute_hi,
                'A sampled absolute inventory decay time is not representable inside its original interval; do not clip or redraw it.')
            parent = measure['parents'][pid]; zero += parent['deposition_status'] == 'zero_deposit'
            daughters.append({'inventory_id': inventory['id'], 'inventory_draw_ordinal': ordinal,
                'origin': 'initial_daughter_inventory', 'new_parent_decay_id': None,
                'library': deepcopy(inventory['library']), 'library_parent_id': pid,
                'source_parent_identity': deepcopy(parent['source_parent_identity']), 'record_source': deepcopy(parent['record_source']),
                'original_inventory_identity': deepcopy(parent['original_inventory_identity']),
                'decay_absolute_ns': death, 'initial_time_ns': inventory['initial_time_ns'],
                'library_decay_mark_mass': 1. / n, 'log_library_decay_mark_mass': -math.log(n),
                'deposition_status': parent['deposition_status'],
                'time_rule': 'A death of the initial stock placed at its decay origin; the decay-response library does not add another random Ba lifetime.'})
        counts.append({'inventory_id': inventory['id'], 'expected_deaths': inventory['expected_deaths'],
            'drawn_initial_daughter_deaths': count, 'zero_deposit_deaths': zero, 'nonzero_deposit_deaths': count - zero,
            'rng_entropy': [seed, index, 0x494E5654], 'rng_state_before': before, 'rng_state_after': deepcopy(rng.bit_generator.state)})
    daughters.sort(key=lambda row: (row['decay_absolute_ns'], row['inventory_id'], row['inventory_draw_ordinal']))
    for ordinal, daughter in enumerate(daughters):
        daughter['population_daughter_id'] = ordinal
    value = {'kind': ROSTER_KIND, 'status': 'saved_joint_inventory_parent_roster_ready',
        'population_model': deepcopy(declaration_binding), 'clock': CLOCK, 'seed': seed,
        'rng_kind': 'numpy.random.PCG64', 'numpy_version': np.__version__,
        'new_parent_roster': deepcopy(new_parent_roster_binding), 'new_parent_population': declaration['parent_population'],
        'inventories': inventories, 'shared_geometry': geometry, 'inventory_counts': counts, 'initial_daughters': daughters,
        'counts': {'new_source_parent_decays': parent_roster['counts']['drawn_initial_parents'],
            'initial_daughter_deaths': len(daughters), 'initial_daughter_zero_deposits': sum(row['zero_deposit_deaths'] for row in counts),
            'initial_daughter_nonzero_deposits': sum(row['nonzero_deposit_deaths'] for row in counts)},
        'source_sha256': _producers(root), 'new_parent_population_draws': int(drew_parent),
        'new_inventory_population_draws': 1, 'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}
    W.write(destination, value)
    return value


class InventoryPopulationResponseReader:
    """One shared response for a saved new-parent roster and separate initial stock."""
    def __init__(self, root, declaration_binding, native_response_identity, channels):
        self.root = Path(root).resolve(); self.binding = deepcopy(declaration_binding)
        self.declaration, _, _, self.loaded, self.public, self.geometry = _load_model(self.root, declaration_binding)
        self.parent_reader = population.PopulationResponseReader(self.root, self.declaration['parent_population'], native_response_identity, channels)
        self.native_identity = deepcopy(native_response_identity); self.channels = deepcopy(channels); self.readers = {}
        try:
            for identity, inventory in self.loaded.items():
                self.readers[identity] = family.ParentResponseReader(self.root, inventory['specification']['library'], native_response_identity, channels)
        except BaseException:
            self.close(); raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.parent_reader.close()
        for reader in self.readers.values():
            reader.close()
        self.readers.clear()

    def sample(self, roster_binding, times_from_trigger_ns, *, trigger_time_ns, family_means=None):
        roster = _read(self.root, roster_binding)
        W.require(roster['kind'] == ROSTER_KIND and roster['population_model'] == self.binding and roster['clock'] == CLOCK and
            roster['new_parent_population'] == self.declaration['parent_population'] and roster['inventories'] == self.public and
            roster['shared_geometry'] == self.geometry, 'Bind the exact new-parent plus initial-stock model and its separately saved joint roster.')
        parent_receipt, parent_mean = self.parent_reader.sample(roster['new_parent_roster'], times_from_trigger_ns,
            trigger_time_ns=trigger_time_ns, family_means=family_means)
        total = np.zeros(parent_receipt['identity']['full_shape']); unavailable = []
        if family_means is not None:
            family_means.update({('initial_inventory',key):np.zeros_like(total) for key in self.loaded})
        if parent_mean is None:
            unavailable.append({'family': 'new_parent_population', 'response': parent_receipt})
        else:
            total += parent_mean
        deaths, identities = [], set(); per_inventory = {key: [0, 0] for key in self.loaded}; previous = -math.inf
        for ordinal, entry in enumerate(roster['initial_daughters']):
            identity, pid, death = entry['inventory_id'], entry['library_parent_id'], entry['decay_absolute_ns']
            W.require(identity in self.loaded and entry['population_daughter_id'] == ordinal and empirical._finite(death) and
                death >= previous and type(entry['inventory_draw_ordinal']) is int and entry['inventory_draw_ordinal'] >= 0 and
                (identity, entry['inventory_draw_ordinal']) not in identities,
                'Preserve every initial-daughter draw identity and original absolute death time.')
            previous = death; identities.add((identity, entry['inventory_draw_ordinal']))
            inventory = self.loaded[identity]; spec, measure = inventory['specification'], inventory['measure']
            lo, hi = spec['decay_interval_ns']
            W.require(type(pid) is int and 0 <= pid < measure['initial_parent_count'] and lo <= death < hi and
                entry['origin'] == 'initial_daughter_inventory' and entry['new_parent_decay_id'] is None and
                entry['library'] == spec['library'] and entry['initial_time_ns'] == spec['initial_time_ns'],
                'Initial daughter decays are separate stock deaths, never fabricated new Cs parent events.')
            mark = measure['parents'][pid]
            W.require(entry['source_parent_identity'] == mark['source_parent_identity'] and entry['record_source'] == mark['record_source'] and
                entry['original_inventory_identity'] == mark['original_inventory_identity'] and
                entry['deposition_status'] == mark['deposition_status'] and entry['library_decay_mark_mass'] == mark['prior_mass'] and
                entry['log_library_decay_mark_mass'] == mark['log_prior_mass'], 'Keep the original complete daughter mark, zero mass and pinned decay-response clock.')
            receipt, mean = self.readers[identity].sample(mark, times_from_trigger_ns, trigger_time_ns=trigger_time_ns, parent_onset_absolute_ns=death)
            row = {'population_daughter_id': ordinal, 'inventory_id': identity, 'inventory_draw_ordinal': entry['inventory_draw_ordinal'],
                'decay_absolute_ns': death, 'daughter_response': receipt}
            deaths.append(row); per_inventory[identity][0] += 1; per_inventory[identity][1] += mark['deposition_status'] == 'zero_deposit'
            if mean is None:
                unavailable.append(deepcopy(row))
            else:
                total += mean
                if family_means is not None and mark['deposition_status']!='zero_deposit':
                    family_means['initial_inventory',identity] += mean
        W.require(len(roster['inventory_counts']) == len(self.loaded) and
            {row['inventory_id'] for row in roster['inventory_counts']} == set(self.loaded), 'Keep every declared initial stock census exactly once.')
        for row in roster['inventory_counts']:
            identity = row['inventory_id']; count, zero = per_inventory[identity]
            W.require((count, zero, count - zero) == (row['drawn_initial_daughter_deaths'], row['zero_deposit_deaths'], row['nonzero_deposit_deaths']) and
                sorted(index for stock, index in identities if stock == identity) == list(range(count)), 'The complete initial-daughter death/zero/nonzero census must close.')
        W.require(roster['counts'] == {'new_source_parent_decays': parent_receipt['identity']['counts']['drawn_initial_parents'],
            'initial_daughter_deaths': len(deaths), 'initial_daughter_zero_deposits': sum(value[1] for value in per_inventory.values()),
            'initial_daughter_nonzero_deposits': len(deaths) - sum(value[1] for value in per_inventory.values())} and np.isfinite(total).all(),
            'Keep new source parents and initial daughter counts separate on one finite shared response.')
        mean = None if unavailable else total
        if unavailable and family_means is not None:
            family_means.clear()
        if mean is not None:
            mean.setflags(write=False)
        empty = not deaths and parent_receipt['identity']['counts']['drawn_initial_parents'] == 0
        identity = {key: deepcopy(parent_receipt['identity'][key]) for key in ('trigger_time_ns', 'sample_times_from_trigger_ns',
            'sample_times_from_trigger_ns_sha256', 'absolute_sample_times_ns_sha256', 'full_shape', 'native_response_identity', 'channels')}
        identity.update(kind=KIND, population_model=self.binding, population_roster=deepcopy(roster_binding), clock=CLOCK,
            new_parent_response=deepcopy(parent_receipt['identity']), initial_inventory_sources=deepcopy(self.public),
            initial_daughter_responses=deaths, counts=deepcopy(roster['counts']), unavailable_components=unavailable,
            mean_V_sha256=None if mean is None else population.known._array_sha(mean),
            composition='Sum all new complete parent families and separate initial-daughter decay marks on the same absolute clock, once before common residual/noise/ADC/selection.',
            partial_sum_policy='Any unavailable complete family makes the total unknown; do not return a partial or fabricated zero response.')
        return {'kind': KIND, 'status': 'unknown_inventory_population_response' if unavailable else
            'available_zero_inventory_population_response' if empty else 'available_inventory_population_response',
            'identity': identity, 'source_sha256': _producers(self.root), 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': SCOPE}, mean


class InventoryPopulationContext(population.PopulationContext):
    """Reuse the shared population kernel with the initial-stock identity attached."""
    def __init__(self, receipt, mean_V, context_metadata, *, onset_support_ns,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1e-6):
        W.require(receipt['kind'] == KIND, 'Use the authenticated joint initial-stock/new-parent response.')
        statuses = {'available_inventory_population_response': 'available_population_response',
            'available_zero_inventory_population_response': 'available_zero_population_response',
            'unknown_inventory_population_response': 'unknown_population_response'}
        W.require(receipt['status'] in statuses, 'Keep joint response availability explicit.')
        bridge = {**deepcopy(receipt), 'kind': population.KIND, 'status': statuses[receipt['status']]}
        super().__init__(bridge, mean_V, context_metadata, onset_support_ns=onset_support_ns,
            quadrature_orders=quadrature_orders, quadrature_log_tolerance=quadrature_log_tolerance)
        self.contract.pop('population_response_identity')
        self.contract.update(kind=MEASUREMENT_KIND, inventory_population_response_identity=deepcopy(receipt['identity']), scope=SCOPE)

    def log_likelihood(self):
        value = super().log_likelihood()
        value.update(kind=KIND + '_conditional_probability', conditioning=deepcopy(self.contract), scope=SCOPE)
        if value['status'] == 'unknown_population_response':
            value['status'] = 'unknown_inventory_population_response'
        return value

    def draw(self, *, count, seed, batch_size=256):
        value = super().draw(count=count, seed=seed, batch_size=batch_size)
        value.update(kind=KIND + '_conditional_draws', conditioning=deepcopy(self.contract), scope=SCOPE)
        if value['status'] == 'unknown_population_response':
            value['status'] = 'unknown_inventory_population_response'
        return value


def evaluate_selection(context, context_metadata, channels, anchor_index, *, count, seed, batch_size=256):
    value, sampled = population.evaluate_selection(context, context_metadata, channels, anchor_index,
        count=count, seed=seed, batch_size=batch_size)
    value.update(kind=KIND + '_selection_frequency', scope=SCOPE)
    if value['status'] == 'unknown_population_response':
        value['status'] = 'unknown_inventory_population_response'
    return value, sampled


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('admit', 'sample'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int); parser.add_argument('--new-parent-roster', type=Path)
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    binding = population._binding(root, args.declaration)
    if args.stage == 'admit':
        W.require(output.is_relative_to(root / '.local') and not output.exists(), 'Save new joint model metadata without replacing scientific originals.')
        value = admit(root, binding); W.write(output, value)
    else:
        parent = None if args.new_parent_roster is None else population._binding(root, args.new_parent_roster)
        value = sample_population(root, binding, output, seed=args.seed, new_parent_roster_binding=parent)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'counts', 'new_native', 'new_noise') if key in value}, allow_nan=False))


if __name__ == '__main__':
    main()
