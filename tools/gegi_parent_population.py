"""Finite independently declared source populations and one shared all34 response.

Sampling is explicit: per source K~Poisson(rate_per_s*duration_ns*1e-9).
Nuclear sources use activity_Bq and decay origins; external mono-gamma sources
use emitted_photons_per_second and emission origins. Full empirical histories
are drawn uniformly including zero deposits. A saved roster is superposed once
on the original absolute clock. No transport/native worker or automatic
score/noise call starts.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import numpy as np

import gegi_empirical_parent_history as empirical
import gegi_cascade_physics_identity as cascade
import gegi_parent_history_response as single
import gegi_known_history_context as known
import scenario_workflow as W

DECLARATION_KIND = 'gegi_finite_parent_population_model_v1'
ROSTER_KIND = 'gegi_saved_complete_parent_population_roster_v1'
KIND = 'gegi_complete_parent_population_response_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_parent_population_adc_target_v1'
CLOCK = 'acquisition_absolute_ns'
INITIAL_STATE_KIND = 'empty_before_declared_parent_birth_interval'
SCOPE = ('Finite explicitly initialized source-parent decay populations. Sources have independent '
    'declared Poisson parent counts, uniform decay-origin times inside their own finite intervals '
    'and iid draws from their entire fixed empirical parent libraries, including true zero deposits. '
    'Birth means the initial parent decay origin used by the full-decay producer, not creation of '
    'a long-lived isotope followed by an erased lifetime. All recorded daughter delays remain. '
    'Empty before the declared interval is a finite startup assumption, not established stationary '
    'nuclear/daughter inventory or an electronic quiet state. Initial Ba inventory is not a Cs parent '
    'and is not generated here. Complete native/linear-electronics responses are superposed before '
    'one common noise/ADC/selector operation; cross-parent nonlinear carrier interactions are not '
    'recomputed. No original single-parent normalization, score or selection draw is reused for '
    'the changed population target. This is not source accuracy, coverage or independence evidence '
    'for selected observed events.')
PHOTON_SCOPE = ('Finite explicitly initialized independent source populations. Nuclear sources use '
    'activity_Bq for initial decay origins; external mono-gamma sources use emitted_photons_per_second '
    'for photon emission origins. These units are never converted or aliased. Each source has a '
    'Poisson count and uniform origin times within its explicitly declared finite interval, with iid '
    'marks from every original complete forward history, including zero Ge deposits. Original source '
    'positions, exact energies and all internal transport/daughter delays stay fixed. Empty before '
    'the interval is a finite startup model, not established stationary radiation/nuclear inventory '
    'or electronic equilibrium. All complete native/linear-electronics responses share one absolute '
    'clock and one subsequent noise/ADC/selection operation; missing native responses remain unknown. '
    'This neither establishes the actual background nor supplies source accuracy or uncertainty coverage.')


def source_rate_per_second(spec, *, source_contract=None):
    """Read a typed source rate; emitted-photon rate and Bq are distinct inputs."""
    source = spec['source_contract'] if source_contract is None else source_contract
    photon = source['id'] == empirical.PHOTON_SOURCE
    key, forbidden = ('emitted_photons_per_second', 'activity_Bq') if photon else ('activity_Bq', 'emitted_photons_per_second')
    W.require(forbidden not in spec and key in spec and empirical._finite(spec[key]) and spec[key] >= 0.,
        'External gamma requires emitted_photons_per_second; nuclear parents require activity_Bq. Declare one nonnegative finite rate in its own unit.')
    return spec[key]


def parent_birth_definition(source_contract):
    return 'emitted_photon_origin' if source_contract['id'] == empirical.PHOTON_SOURCE else 'initial_source_parent_decay_origin'


def _scope(sources):
    return PHOTON_SCOPE if any(source['source_contract']['id'] == empirical.PHOTON_SOURCE for source in sources) else SCOPE


def _binding(root, path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(root), 'Keep population files within this project.')
    return {'ref': path.relative_to(root).as_posix(), 'sha256': W.sha(path)}


def _read(root, item):
    W.require(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Bind population inputs by exact ref and SHA256.')
    path = W.safe_path(root, item['ref'])
    W.require(W.sha(path) == item['sha256'], 'A saved population input changed: ' + item['ref'])
    return W.read(path)


def _producers():
    return {**single._producers(), 'tools/gegi_empirical_parent_history.py': W.sha(empirical.__file__),
            'tools/gegi_cascade_physics_identity.py': W.sha(cascade.__file__),
            'tools/' + Path(__file__).name: W.sha(__file__)}


def _load_model(root, declaration_binding):
    declaration = _read(root, declaration_binding)
    W.require(declaration.get('kind') == DECLARATION_KIND and declaration.get('clock') == CLOCK,
        'Declare the independent Poisson/full-parent finite startup model on the absolute acquisition clock.')
    sources = declaration['sources']
    W.require(type(sources) is list and sources and len({source['id'] for source in sources}) == len(sources),
        'Declare uniquely identified physical source components and their original complete libraries.')
    loaded, public = {}, []
    geometry = None; cascade_comparison = None
    for spec in sources:
        W.require(type(spec['id']) is str and spec['id'], 'Each source needs its own explicit physical identity.')
        interval = spec['parent_birth_interval_ns']; initial = spec['initial_state']
        W.require(type(interval) is list and len(interval) == 2 and all(empirical._finite(value) for value in interval) and
            interval[0] < interval[1] and type(initial) is dict and initial.get('kind') == INITIAL_STATE_KIND and
            type(initial.get('description')) is str and initial['description'].strip(),
            'Declare finite absolute parent-origin bounds and the empty-before-interval nuclear-family initial state explicitly.')
        measure = empirical.load_measure(root, spec['library'])
        rate = source_rate_per_second(spec, source_contract=measure['source_contract'])
        cascade_identity = cascade.from_library(root, measure)
        comparison = cascade.require_known(cascade_identity)
        W.require(cascade_comparison is None or comparison == cascade_comparison,
            'Population libraries have different known gamma angular-correlation/spin-limit physics.')
        cascade_comparison = comparison
        expected = rate * ((interval[1] - interval[0]) * 1e-9)
        W.require(math.isfinite(expected), 'The declared physical expected parent count is outside finite numerical representation; it is not truncated.')
        provenance = measure['provenance']; gdml = provenance['transport_inputs']['geometry.gdml']
        same_geometry = {'model_contract': measure['model_contract'], 'coordinate_transform': measure['coordinate_transform'],
            'geometry_gdml_sha256': gdml['sha256'], 'physics': provenance['physics'], 'material_tables': provenance['material_tables']}
        if geometry is None:
            geometry = same_geometry
        W.require(same_geometry == geometry, 'Population libraries must share the same detector/material/transport geometry and physics; sources cannot be moved by waveform replay.')
        temporal = measure.get('temporal_contract', empirical.source_parent_contract(measure['source_contract']))
        row = {**deepcopy(spec), 'library_id': measure['library_id'], 'source_contract': measure['source_contract'],
            'source_position_global_mm': measure['source_contract']['position_global_mm'],
            'initial_parent_count': measure['initial_parent_count'], 'temporal_contract': temporal,
            'expected_parent_count': expected, 'parent_birth_definition': parent_birth_definition(measure['source_contract']),
            'library_census': measure['census']}
        if measure['source_contract']['id'] == empirical.PHOTON_SOURCE:
            row.update(source_family=empirical.PHOTON_FAMILY, root_entity='emitted_photon',
                emitted_photon_count=measure['emitted_photon_count'], rate_unit='emitted_photons_per_second')
        loaded[spec['id']] = {'specification': row, 'measure': measure,
            'cascade_gamma_physics_identity': cascade_identity}
        public.append(row)
    return declaration, loaded, public, geometry


def admit(root, declaration_binding):
    """Read/admit a model without sampling or constructing a response."""
    root = Path(root).resolve()
    declaration, loaded, sources, geometry = _load_model(root, declaration_binding)
    return {'kind': DECLARATION_KIND, 'status': 'admitted_finite_parent_population_model',
        'declaration': deepcopy(declaration_binding), 'clock': CLOCK, 'sources': sources,
        'shared_geometry': geometry, 'source_independence': 'Explicit model assumption: independent source Poisson processes and iid empirical parent marks.',
        'cascade_gamma_physics_identity': cascade.require_known(next(iter(loaded.values()))['cascade_gamma_physics_identity']),
        'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': _scope(sources)}


def sample_population(root, declaration_binding, *, seed):
    """Explicitly draw one untruncated finite population, including K=0.

    The returned roster retains source-local draw labels even after sorting by
    absolute origin time. The numerical Poisson sampler's own representability
    failure propagates; no maximum K, rejection/redraw or tail conditioning is
    imposed. Sampling this finite model is distinct from radiation transport.
    """
    root = Path(root).resolve()
    W.require(type(seed) is int and 0 <= seed < 2**64, 'Declare the original uint64 population seed.')
    declaration, loaded, sources, geometry = _load_model(root, declaration_binding)
    parents, counts = [], []
    for source_index, source in enumerate(sources):
        rng = np.random.Generator(np.random.PCG64([seed, source_index, 0x504F5055]))
        before = deepcopy(rng.bit_generator.state)
        count = int(rng.poisson(source['expected_parent_count']))
        measure = loaded[source['id']]['measure']; n = measure['initial_parent_count']; lo, hi = source['parent_birth_interval_ns']
        zero, nonzero = 0, 0
        for ordinal in range(count):
            pid = int(rng.integers(0, n)); birth = float(rng.uniform(lo, hi)); parent = measure['parents'][pid]
            is_zero = parent['deposition_status'] == 'zero_deposit'
            zero += is_zero; nonzero += not is_zero
            parents.append({'source_id': source['id'], 'source_draw_ordinal': ordinal,
                'library': deepcopy(source['library']), 'library_parent_id': pid,
                'source_parent_identity': deepcopy(parent['source_parent_identity']),
                'record_source': deepcopy(parent['record_source']),
                'parent_birth_absolute_ns': birth, 'parent_birth_definition': source['parent_birth_definition'],
                'library_parent_mass': 1. / n, 'log_library_parent_mass': -math.log(n),
                'deposition_status': parent['deposition_status']})
        counts.append({'source_id': source['id'], 'expected_parent_count': source['expected_parent_count'],
            'drawn_initial_parents': count, 'zero_deposit_parents': zero, 'nonzero_deposit_parents': nonzero,
            'source_rng_entropy': [seed, source_index, 0x504F5055], 'rng_state_before': before,
            'rng_state_after': deepcopy(rng.bit_generator.state)})
    parents.sort(key=lambda row: (row['parent_birth_absolute_ns'], row['source_id'], row['source_draw_ordinal']))
    for ordinal, parent in enumerate(parents):
        parent['population_parent_id'] = ordinal
    return {'kind': ROSTER_KIND, 'status': 'saved_population_draw_ready', 'population_model': deepcopy(declaration_binding),
        'clock': CLOCK, 'seed': seed, 'rng_kind': 'numpy.random.PCG64', 'numpy_version': np.__version__,
        'sampling_measure': ('Per-source Poisson count, iid uniform complete-library marks and iid uniform absolute origins with each source explicitly typed as nuclear decay or external photon emission; labels retained, chronological sorting is representation only.' if
            any(source['source_contract']['id'] == empirical.PHOTON_SOURCE for source in sources) else
            'Per-source Poisson count, iid uniform complete-library parent marks and iid uniform absolute initial-parent decay origins; labels retained, chronological sorting is representation only.'),
        'sources': sources, 'shared_geometry': geometry, 'source_counts': counts, 'parents': parents,
        'counts': {'drawn_initial_parents': len(parents), 'zero_deposit_parents': sum(row['zero_deposit_parents'] for row in counts),
            'nonzero_deposit_parents': sum(row['nonzero_deposit_parents'] for row in counts)},
        'source_sha256': _producers(), 'new_population_draws': 1, 'new_transport': 0,
        'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': _scope(sources)}


class PopulationResponseReader:
    """Reuse sealed native readers across saved population rosters; never start workers."""
    def __init__(self, root, declaration_binding, native_response_identity, channels):
        self.root = Path(root).resolve(); self.binding = deepcopy(declaration_binding)
        _, self.sources, self.public_sources, self.geometry = _load_model(self.root, declaration_binding)
        self.native_identity = deepcopy(native_response_identity); self.channels = deepcopy(channels)
        self.readers = {}
        W.require(self.geometry['model_contract']['model_sha256'] == native_response_identity['model_sha256'],
            'Every population source must use the same original detector/native model as the observation.')
        try:
            for sid, source in self.sources.items():
                self.readers[sid] = single.ParentResponseReader(self.root, source['specification']['library'], native_response_identity, channels)
        except BaseException:
            self.close(); raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        for reader in self.readers.values():
            reader.close()
        self.readers.clear()

    def sample(self, roster_binding, times_from_trigger_ns, *, trigger_time_ns, family_means=None):
        """Return one summed all34 mean, or None if any complete parent is unknown."""
        roster = _read(self.root, roster_binding); times = np.asarray(times_from_trigger_ns, dtype=float)
        W.require(roster['kind'] == ROSTER_KIND and roster['population_model'] == self.binding and
            roster['clock'] == CLOCK and roster['sources'] == self.public_sources and roster['shared_geometry'] == self.geometry and
            times.ndim == 1 and len(times) >= 3 and np.isfinite(times).all() and np.all(np.diff(times) > 0.) and
            empirical._finite(trigger_time_ns), 'Bind the complete saved population and original increasing absolute ADC clock.')
        total = np.zeros((34, len(times))); receipts, unknown, identities = [], [], set()
        if family_means is not None:
            family_means.update({('new_parent',sid):np.zeros_like(total) for sid in self.sources})
        source_counts = {sid: 0 for sid in self.sources}; source_zero = {sid: 0 for sid in self.sources}
        previous_time = -math.inf
        for ordinal, entry in enumerate(roster['parents']):
            sid = entry['source_id']; pid = entry['library_parent_id']; birth = entry['parent_birth_absolute_ns']
            W.require(sid in self.sources and entry['population_parent_id'] == ordinal and empirical._finite(birth) and
                birth >= previous_time and type(entry['source_draw_ordinal']) is int and entry['source_draw_ordinal'] >= 0 and
                (sid, entry['source_draw_ordinal']) not in identities, 'Preserve every source/draw/population identity and original chronological birth time.')
            previous_time = birth; identities.add((sid, entry['source_draw_ordinal']))
            source = self.sources[sid]; model = source['specification']; measure = source['measure']; lo, hi = model['parent_birth_interval_ns']
            W.require(type(pid) is int and 0 <= pid < measure['initial_parent_count'] and lo <= birth < hi and
                entry['library'] == model['library'] and entry['parent_birth_definition'] == model['parent_birth_definition'],
                'Keep the declared source library, complete original mark and finite typed decay/emission-origin interval.')
            parent = measure['parents'][pid]
            W.require(entry['source_parent_identity'] == parent['source_parent_identity'] and entry['record_source'] == parent['record_source'] and
                entry['deposition_status'] == parent['deposition_status'] and entry['library_parent_mass'] == parent['prior_mass'] and
                entry['log_library_parent_mass'] == parent['log_prior_mass'], 'Do not drop zero parents, select deposits or alter original parent-library mass.')
            receipt, mean = self.readers[sid].sample(parent, times, trigger_time_ns=trigger_time_ns, parent_onset_absolute_ns=birth)
            source_counts[sid] += 1; source_zero[sid] += parent['deposition_status'] == 'zero_deposit'
            saved = {'population_parent_id': ordinal, 'source_id': sid, 'source_draw_ordinal': entry['source_draw_ordinal'],
                'library_parent_id': pid, 'parent_birth_absolute_ns': birth, 'parent_response': receipt}
            receipts.append(saved)
            if mean is None:
                unknown.append(deepcopy(saved))
            else:
                total += mean
                if family_means is not None and parent['deposition_status']!='zero_deposit':
                    family_means['new_parent',sid] += mean
        W.require(len(roster['source_counts']) == len(self.sources) and
            {row['source_id'] for row in roster['source_counts']} == set(self.sources),
            'Keep every declared source count exactly once, including zero-count sources.')
        for counted in roster['source_counts']:
            sid = counted['source_id']; count = source_counts[sid]
            W.require(counted['drawn_initial_parents'] == count and counted['zero_deposit_parents'] == source_zero[sid] and
                counted['nonzero_deposit_parents'] == count - source_zero[sid] and
                sorted(index for source, index in identities if source == sid) == list(range(count)),
                'The complete original source-parent Poisson roster and zero/nonzero census must close.')
        W.require(roster['counts'] == {'drawn_initial_parents': len(receipts), 'zero_deposit_parents': sum(source_zero.values()),
            'nonzero_deposit_parents': len(receipts) - sum(source_zero.values())} and np.isfinite(total).all(),
            'Keep the complete population denominator and finite all34 shared mean.')
        status = 'unknown_population_response' if unknown else 'available_zero_population_response' if not receipts else 'available_population_response'
        mean = None if unknown else total
        if unknown and family_means is not None:
            family_means.clear()
        if mean is not None:
            mean.setflags(write=False)
        absolute = times + trigger_time_ns
        W.require(np.isfinite(absolute).all(), 'The absolute original sample clock must remain finite.')
        identity = {'kind': KIND, 'population_model': self.binding, 'population_roster': deepcopy(roster_binding),
            'clock': CLOCK, 'trigger_time_ns': float(trigger_time_ns), 'sample_times_from_trigger_ns': times.tolist(),
            'sample_times_from_trigger_ns_sha256': known._array_sha(times),
            'absolute_sample_times_ns_sha256': known._array_sha(absolute), 'full_shape': [34, len(times)],
            'native_response_identity': deepcopy(self.native_identity), 'channels': deepcopy(self.channels),
            'sources': deepcopy(self.public_sources), 'counts': deepcopy(roster['counts']),
            'parents': receipts, 'unavailable_components': unknown,
            'mean_V_sha256': None if mean is None else known._array_sha(mean),
            'composition': 'Sum every complete parent on the same absolute clock using the common linear native/two-pole response; apply residual state, noise, quantization and selector only to the total.',
            'partial_sum_policy': 'Any unavailable complete parent makes the whole population unavailable; never substitute a partial sum or zero.'}
        return {'kind': KIND, 'status': status, 'identity': identity, 'source_sha256': _producers(),
            'new_transport': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0, 'scope': _scope(self.public_sources)}, mean


def sample_roster(root, declaration_binding, roster_binding, times_from_trigger_ns, *,
                  trigger_time_ns, native_response_identity, channels):
    with PopulationResponseReader(root, declaration_binding, native_response_identity, channels) as reader:
        return reader.sample(roster_binding, times_from_trigger_ns, trigger_time_ns=trigger_time_ns)


class PopulationContext:
    """One common pre/full exact-bin target and noise sampler for the entire population."""
    def __init__(self, receipt, mean_V, context_metadata, *, onset_support_ns,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1e-6):
        W.require(receipt.get('kind') == KIND and receipt['status'] in ('available_population_response',
            'available_zero_population_response', 'unknown_population_response'), 'Use one authenticated complete-population response.')
        identity = deepcopy(receipt['identity']); self.trigger_time_ns = identity['trigger_time_ns']
        self.scope = receipt['scope']
        times = (np.arange(context_metadata['first_sample_index'], context_metadata['stop_sample_index']) *
            context_metadata['sample_period_ns'] + context_metadata['adc_phase_ns'] - self.trigger_time_ns)
        W.require(times.tolist() == identity['sample_times_from_trigger_ns'], 'Use the exact original full ADC sample clock.')
        available = receipt['status'] != 'unknown_population_response'
        W.require((mean_V is not None) == available and (not available or known._array_sha(mean_V) == identity['mean_V_sha256']),
            'An unavailable population stays unknown; retain the complete shared mean hash.')
        single.selector_module.ConditionalSelector(context_metadata, identity['channels'])
        identity['status'] = 'available_known_native_history' if available else 'unknown_native_history'
        fixed = known.KnownNativeHistory(mean_V, identity['status'], identity)
        self._engine = known.KnownHistoryContext(context_metadata['adc_codes'], times, trigger_time_ns=self.trigger_time_ns,
            onset_support_ns=onset_support_ns, known_history=fixed, quadrature_orders=quadrature_orders,
            quadrature_log_tolerance=quadrature_log_tolerance)
        self._zero = np.zeros(self._engine.codes.shape); self._zero.setflags(write=False)
        self.contract = deepcopy(self._engine.contract); self.contract.pop('same_declared_background_contract')
        self.contract.update(kind=MEASUREMENT_KIND, population_response_identity=deepcopy(receipt['identity']),
            observed_full_adc_codes_sha256=single.storage.sha(np.asarray(context_metadata['adc_codes'], dtype='<i2', order='C').tobytes()),
            observed_context_metadata_sha256=W.digest({key: value for key, value in context_metadata.items() if key != 'adc_codes'}),
            population_input_role='All complete parents form one fixed shared offset, including every pre frame; extra trial input is zero.',
            population_prior_rule='Population target requires its own D(pre)-weighted numerator and shared-selector normalization; old single-parent normalizers/noise are not reused.',
            scope=self.scope)

    def log_likelihood(self):
        value = self._engine.log_likelihood(self._zero); value.pop('same_declared_background_contract', None)
        value.update(kind=KIND + '_conditional_probability', conditioning=deepcopy(self.contract), scope=self.scope)
        if value['status'] == 'unknown_native_history':
            value['status'] = 'unknown_population_response'
        value['pre_evidence'] = single.pre_evidence(value)
        return value

    def draw(self, *, count, seed, batch_size=256):
        value = self._engine.draw(self._zero, count=count, seed=seed, batch_size=batch_size)
        value.pop('same_declared_background_contract', None)
        value.update(kind=KIND + '_conditional_draws', conditioning=deepcopy(self.contract), scope=self.scope)
        value['pre_means_role'] = 'Residual homogeneous two-pole contribution, excluding the complete shared population.'
        if value['status'] == 'unknown_native_history':
            value['status'] = 'unknown_population_response'
        return value


def evaluate_selection(context, context_metadata, channels, anchor_index, *, count, seed, batch_size=256):
    """Explicitly draw/ select the one total population, never its parents separately."""
    selector = single.selector_module.ConditionalSelector(context_metadata, channels)
    W.require(type(anchor_index) is int and selector.clock.sample_time_ns(anchor_index) == context.trigger_time_ns,
        'Retain the original fixed trigger anchor and absolute ADC clock.')
    sampled = context.draw(count=count, seed=seed, batch_size=batch_size)
    if sampled['status'] != 'completed':
        return {'kind': KIND + '_selection_frequency', 'status': 'unknown_population_response', 'declared_draws': count,
            'evaluated_draws': 0, 'selected_count': 0, 'unknown_count': count, 'conditioning': deepcopy(context.contract), 'scope': context.scope}, None
    decisions = selector.evaluate_draws(sampled['codes'])['rows']
    flags = [single.selection_module.anchor_event(row, anchor_index) for row in decisions]
    k, u = sum(value is True for value in flags), sum(value is None for value in flags)
    return {'kind': KIND + '_selection_frequency', 'status': 'completed_with_unknown_selection' if u else 'completed',
        'declared_draws': count, 'evaluated_draws': count, 'selected_count': k, 'unknown_count': u,
        'noise_seed': seed, 'anchor_index': anchor_index, 'conditioning': deepcopy(context.contract), 'scope': context.scope}, sampled


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('admit', 'sample'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seed', type=int)
    args = parser.parse_args(); root = args.root.resolve(); output = args.output.resolve()
    W.require(output.is_relative_to(root / '.local') and not output.exists(), 'Keep new population metadata/rosters separate from scientific originals.')
    item = _binding(root, args.declaration)
    value = admit(root, item) if args.stage == 'admit' else sample_population(root, item, seed=args.seed)
    W.write(output, value)
    print(json.dumps({key: value[key] for key in ('kind', 'status', 'counts', 'new_population_draws', 'new_native', 'new_noise') if key in value}, allow_nan=False))


if __name__ == '__main__':
    main()
