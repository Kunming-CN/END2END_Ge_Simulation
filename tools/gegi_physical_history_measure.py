"""Export the existing empirical Sobol measure as weighted two-interaction histories.

Branches are integration alternatives, not additional emitted photons. Raw
proposal weights are taken unchanged from transmitted_weights and divided by
the original proposal count, never by hits, exported rows or native support.
This is a nominal single-photon point-deposit measure, not transport validation,
a cascade model, a source fit or a converged ADC-selection integral.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import time

import numpy as np

import gegi_cached_empirical_normalization as normalization
import gegi_candidate_empirical_prepare as preparation
import gegi_event_store as storage
import gegi_passive_source as passive
import scenario_workflow as W


KIND = 'gegi_empirical_physical_history_measure_v1'
C_MM_PER_NS = 299.792458
empirical = normalization.empirical
shared = empirical.ideal_shared
ideal = shared.ideal
PROBE = Path('.local/gegi-reconstruction-v1/photon-continuation-v1')


def ranges(indices):
    """Lossless half-open ranges of original integer row IDs."""
    values = sorted(map(int, indices))
    output = []
    for value in values:
        if output and output[-1][1] == value:
            output[-1][1] = value+1
        else:
            output.append([value, value+1])
    return output


def unprocessed_ranges(indices, total):
    output, cursor = [], 0
    for start, stop in ranges(indices):
        if cursor < start:
            output.append([cursor, start])
        cursor = stop
    if cursor < total:
        output.append([cursor, total])
    return output


def array_binding(value, dtype='<f8'):
    array = np.asarray(value, dtype=dtype, order='C')
    return dict(shape=list(array.shape), dtype=dtype, sha256=storage.sha(array.tobytes()))


def sample_histories(*, crystal, source_mm, draws, factors, energy_trace, incident_keV, seed,
                     source_id='declared_source', source_model=None, proposal_count=None, sobol_row_indices=None):
    """Return histories/census for one source, scramble and exact incident line.

    Caller-supplied factors/trace are the unchanged empirical_factors outputs.
    Explicit proposal_count and original indices support additive partial exports;
    a partial export never renormalizes its weights to the processed prefix.
    """
    u = np.asarray(draws, dtype=float)
    W.require(u.ndim == 2 and u.shape[1] == 9 and len(u) > 0 and np.isfinite(u).all() and
              np.all((u >= 0.) & (u < 1.)), 'Use finite original nine-dimensional Sobol rows in [0,1)')
    total = len(u) if proposal_count is None else proposal_count
    ids = np.arange(len(u), dtype=int) if sobol_row_indices is None else np.asarray(sobol_row_indices)
    W.require(type(total) is int and total >= len(u) and ids.shape == (len(u),) and
              np.issubdtype(ids.dtype, np.integer) and len(set(map(int, ids))) == len(ids) and
              np.all((ids >= 0) & (ids < total)), 'Keep unique original Sobol IDs and their original proposal denominator')
    W.require(type(seed) is int and seed >= 0 and type(source_id) is str and bool(source_id) and
              math.isfinite(incident_keV) and incident_keV > 0., 'Declare source ID, scramble seed and exact incident energy')
    source = np.asarray(source_mm, dtype=float)
    W.require(source.shape == (3,) and np.isfinite(source).all(), 'Use a finite declared XYZ source in mm')
    intermediate = np.asarray(energy_trace['intermediate_keV'])
    outgoing = np.asarray(energy_trace['second_outgoing_keV'])
    W.require(intermediate.shape == outgoing.shape == (len(u),) and np.isfinite(intermediate).all() and
              np.isfinite(outgoing).all() and np.all((intermediate >= 0.) & (intermediate <= incident_keV)) and
              np.all((outgoing >= 0.) & (outgoing <= intermediate)), 'Retain physical finite energy bookkeeping without clipping')
    ray = shared.first_rays(crystal, source, u)
    weights, missing_bound = normalization.transmitted_weights(crystal, ray, factors, incident_keV, source_model)
    W.require(weights.shape == (len(u), 4) and np.isfinite(weights).all() and np.all(weights >= 0.),
              'The original source measure must contain finite nonnegative proposal weights')
    idx, uv = ray['indices'], ray['uniforms']
    rate = factors['first']
    _, first_travel = ideal.competing_ray(rate.total_per_mm, rate.compton_per_mm, ray['first_chord'], uv[:, 2])
    first = source+(ray['entry']+first_travel)[:, None]*ray['directions']
    scattered = ideal.directions(ray['directions'], 2*uv[:, 3], 2*math.pi*uv[:, 4])
    _, remaining = ideal.ray_intervals(crystal, first, scattered)
    total_rate, photo_rate, compton_rate = factors['second'][idx].T
    # Preserve each branch's own competing-ray draw, even though the current
    # common-total truncated exponential gives equal conditional flight lengths.
    _, absorption_travel = ideal.competing_ray(total_rate, photo_rate, remaining, uv[:, 5])
    _, escape_travel = ideal.competing_ray(total_rate, compton_rate, remaining, uv[:, 5])
    second_absorption = first+absorption_travel[:, None]*scattered
    second_escape = first+escape_travel[:, None]*scattered
    exiting = ideal.directions(scattered, 2*uv[:, 6], 2*math.pi*uv[:, 7])
    _, exit_path = ideal.ray_intervals(crystal, second_escape, exiting)
    normals, offsets = crystal
    W.require(all(np.all(points@normals.T <= offsets+1e-9) for points in
                  (first, second_absorption, second_escape)), 'Sampled interaction vertices left the declared Ge geometry')
    known = np.asarray(factors['known'], dtype=bool)
    W.require(known.shape == (len(u),), 'Keep the original exit-rate availability vector')
    histories = []
    for slot, local_row in enumerate(idx):
        original_row = int(ids[local_row])
        for branch, column, second, travel in (
                ('absorption', 1, second_absorption[slot], absorption_travel[slot]),
                ('escape', 2, second_escape[slot], escape_travel[slot])):
            raw = float(weights[local_row, column])
            unknown = float(weights[local_row, 3]) if branch == 'escape' else 0.
            # Zero physical weight is retained in the compact census. There is
            # no energy, detector-cell or native-support eligibility cut.
            if raw == 0. and unknown == 0.:
                continue
            final_energy = 0. if branch == 'absorption' else float(outgoing[local_row])
            deposits = [float(incident_keV-intermediate[local_row]), float(intermediate[local_row]-final_energy)]
            separation = math.dist(first[slot], second)
            source_distance = math.dist(source, first[slot])
            histories.append(dict(history_id=f'{source_id}:{seed}:{original_row}:{float(incident_keV)!r}:{branch}',
                source_id=source_id, seed=seed, sobol_row_index=original_row, incident_keV=float(incident_keV), branch=branch,
                status='weighted_known_history' if branch == 'absorption' or known[local_row] else 'unknown_exit_rate',
                native_requestable=True, native_support_status='not_evaluated',
                first_mm=first[slot].tolist(), second_mm=second.tolist(), deposited_energies_keV=deposits,
                intermediate_keV=float(intermediate[local_row]), outgoing_keV=final_energy,
                first_ge_travel_mm=float(first_travel[slot]), second_ge_travel_mm=float(travel),
                source_to_first_distance_mm=source_distance, source_to_first_time_ns=source_distance/C_MM_PER_NS,
                interaction_offsets_ns=[0., separation/C_MM_PER_NS],
                time_reference='First interaction is conditioned to relative zero; recorded source flight is not an emission clock or ADC onset.',
                escape_exit_path_mm=float(exit_path[slot]) if branch == 'escape' else None,
                proposal_weight=raw, per_emitted_photon_weight=raw/total,
                unresolved_proposal_weight=unknown, per_emitted_photon_unknown_weight=unknown/total,
                unresolved_weight_interpretation='Uninitialized exit-rate sample upper mass; not additional known probability.',
                energy_balance_error_keV=math.fsum((*deposits, final_energy, -incident_keV))))
    categories = {}
    hit = ray['hit']
    for branch, column in (('absorption', 1), ('escape', 2)):
        unknown = hit & ~known if branch == 'escape' else np.zeros(len(u), dtype=bool)
        raw = weights[:, column]
        categories[branch] = dict(
            known_positive_rows=ranges(ids[hit & ~unknown & (raw > 0.)]),
            known_zero_weight_hit_rows=ranges(ids[hit & ~unknown & (raw == 0.)]),
            unknown_positive_rows=ranges(ids[unknown & (weights[:, 3] > 0.)]),
            unknown_zero_weight_hit_rows=ranges(ids[unknown & (weights[:, 3] == 0.)]))
    fields = shared.FIELDS
    summary = {name: float(np.sum(weights[:, i])/total) for i, name in enumerate(fields)}
    exported = dict(contained_photoelectric=math.fsum(h['per_emitted_photon_weight'] for h in histories if h['branch'] == 'absorption'),
        known_compton_and_escape=math.fsum(h['per_emitted_photon_weight'] for h in histories if h['branch'] == 'escape'),
        unresolved_escape_sample_mass=math.fsum(h['per_emitted_photon_unknown_weight'] for h in histories))
    differences = {key: exported[key]-summary[key] for key in exported}
    W.require(all(abs(error) <= 64*np.finfo(float).eps*max(abs(summary[key]), np.finfo(float).tiny)
                  for key, error in differences.items()), 'Exported raw/N branch mass differs from the original normalizer')
    return dict(histories=histories,
        census=dict(proposal_count=total, processed_proposal_rows=len(u), processed_sobol_rows=ranges(ids),
            unprocessed_sobol_rows=unprocessed_ranges(ids, total), missed_sobol_rows=ranges(ids[~hit]),
            branch_rows=categories, exported_histories=len(histories), ranges_are='half-open [start,stop)',
            branch_alternatives='Absorption and escape are weighted alternatives for each row, not two emitted photons.'),
        weight_summary=dict(reference_per_emitted_photon_mass=summary, exported_per_emitted_photon_mass=exported,
            exported_minus_reference=differences, uninitialized_exit_mass_analytic_upper_bound=missing_bound,
            analytic_bound_scope='Separate conservative bound; do not add it again to the unresolved sample mass.',
            proposal_denominator=total, complete_proposal_set=len(u) == total,
            interpretation='Per one scramble and incident line; /N is already applied. Do not divide again, normalize by '
                'exported/native-supported rows, or combine lines/scrambles without declared outer weights.'),
        numerical_binding=dict(draws=array_binding(u),
            energy_trace={name: array_binding(value) for name, value in energy_trace.items()},
            factors={name: array_binding(factors[name], '|u1' if name == 'known' else '<f8')
                     for name in ('first_angle', 'second_angle', 'second', 'known', 'exit_rate')},
            first_rates_per_mm={name: float(getattr(rate, name)) for name in
                                ('total_per_mm', 'photoelectric_per_mm', 'compton_per_mm')}))


def export(args):
    """Bind the existing initialized context and write one compact physical set."""
    started = time.perf_counter()
    W.require(not args.output.exists(), 'Preserve existing physical measures; choose a fresh export')
    normal, plan, kernel = map(W.read, (args.normalization, args.grid, args.kernel))
    W.require(len(set(args.incident_kev)) == len(args.incident_kev) and
              all(energy in kernel['incident_energies_keV'] for energy in args.incident_kev), 'Use supported exact incident lines')
    W.require(type(args.power) is int and args.power >= 0, 'Use a nonnegative Sobol power')
    rates, basis = preparation.coefficient_inputs(args.rate_table, args.geometry, args.kernel, normal, args.grid)
    rate_at, outgoing_total = preparation.BANK.trial.rate_functions(rates)
    crystal = preparation.photon.ge_halfspaces_from_gdml(args.geometry)
    model = passive.load(args.passive_rates, args.geometry, args.incident_kev)
    if args.source_trial_index is not None:
        W.require(0 <= args.source_trial_index < len(plan['selected_trials']), 'Choose an existing declared source trial')
        source = plan['selected_trials'][args.source_trial_index]['source_mm']
    else:
        source = args.source_mm
    W.require(model.admissible(source), 'Use an external source admissible in the existing canonical passive/world domain')
    draws = empirical.sobol_draws(args.seed, args.power)
    lines = []
    for incident in args.incident_kev:
        factors, trace = empirical.empirical_factors(draws, kernel, incident, rate_at, outgoing_total, (min(rates), max(rates)))
        lines.append(dict(incident_keV=incident, **sample_histories(crystal=crystal, source_mm=source, draws=draws,
            factors=factors, energy_trace=trace, incident_keV=incident, seed=args.seed, source_id=args.source_id,
            source_model=model, proposal_count=2**args.power)))
    bindings = {name: dict(ref=str(getattr(args, name)), sha256=W.sha(getattr(args, name))) for name in
                ('normalization', 'grid', 'kernel', 'geometry', 'passive_rates')}
    bindings['rate_tables'] = [dict(ref=str(path), sha256=W.sha(path)) for path in args.rate_table]
    bindings['sampler'] = dict(ref=Path(__file__).resolve().relative_to(W.ROOT).as_posix(), sha256=W.sha(__file__))
    if args.experiment is not None:
        bindings['experiment'] = dict(ref=str(args.experiment), sha256=W.sha(args.experiment))
        experiment = W.read(args.experiment)
        W.require(experiment['kind'] == 'gegi_physical_adc_prefix_declaration_v1' and
                  experiment['source_id'] == args.source_id and experiment['source_mm'] == list(source) and
                  args.incident_kev == [experiment['incident_keV']] and args.seed == experiment['sobol_seed'] and
                  args.power == experiment['sobol_power'] and 2**args.power == experiment['proposal_count'],
                  'Physical sampling differs from the predeclared experiment')
        physical_inputs = {str(Path(getattr(args, name)).resolve()): bindings[name]['sha256'] for name in
                           ('normalization', 'grid', 'kernel', 'geometry', 'passive_rates')}
        physical_inputs.update({str(path.resolve()): W.sha(path) for path in args.rate_table})
        W.require(physical_inputs == {str((W.ROOT/ref).resolve()): digest for ref, digest in experiment['input_sha256'].items()},
                  'Use exactly the existing empirical/model/rate inputs declared by the experiment')
    result = dict(kind=KIND, source_id=args.source_id, source_mm=list(source), source_trial_index=args.source_trial_index,
        seed=args.seed, power=args.power, proposal_count=2**args.power, incident_lines_keV=args.incident_kev,
        histories=[history for line in lines for history in line['histories']],
        line_census=[dict(incident_keV=line['incident_keV'], **line['census']) for line in lines],
        weight_summary=[dict(incident_keV=line['incident_keV'], **line['weight_summary']) for line in lines],
        numerical_binding=[dict(incident_keV=line['incident_keV'], **line['numerical_binding']) for line in lines],
        bindings=bindings,
        coordinate_frame=dict(position_frame='canonical_transport_world_mm',
            halfspace_implementation='gegi_photon_continuation.ge_halfspaces_from_gdml',
            world_to_native_transform_status='Not applied here; the native bridge must verify composed GDML placement and SSD model identity.'),
        context_binding=dict(base_rate_basis=basis, source_response=model.describe(),
            input_sha256={name: W.sha(getattr(args, name)) for name in ('normalization', 'grid', 'kernel', 'geometry', 'passive_rates')},
            rate_tables=[dict(ref=str(path), sha256=W.sha(path)) for path in args.rate_table]),
        source_sha256={Path(p).name: W.sha(p) for p in (__file__, normalization.__file__, empirical.__file__, shared.__file__,
            ideal.__file__, preparation.__file__, preparation.photon.__file__, passive.__file__)}, software=preparation.BANK.software(),
        speed_of_light_mm_per_ns=C_MM_PER_NS, elapsed_seconds=time.perf_counter()-started,
        scope='Nominal empirical single-photon two-interaction point-deposit quadrature with matching initialized rates '
              'and unscattered passive survival. No nuclear cascade, new transport/native/field solve, ADC selection, '
              'source fit or independent validation. No energy/native-support threshold. These coarse histories are a '
              'physical-measure-to-native/ADC prefix, not a converged high-dimensional source likelihood.')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        stream.write(W.encoded(result)+b'\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    position = p.add_mutually_exclusive_group(required=True)
    position.add_argument('--source-trial-index', type=int)
    position.add_argument('--source-mm', type=float, nargs=3)
    p.add_argument('--source-id', default='declared_source')
    p.add_argument('--incident-kev', type=float, action='append', required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--power', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--experiment', type=Path, help='Bind an existing predeclared experiment without changing it.')
    p.add_argument('--normalization', type=Path, default=PROBE/'cached-empirical-normalization-full.json')
    p.add_argument('--grid', type=Path, default=PROBE/'source-trial-response-plan.json')
    p.add_argument('--kernel', type=Path, default=PROBE/'first-scatter-energy-kernel.json')
    p.add_argument('--geometry', type=Path, default=PROBE/'geometry.gdml')
    p.add_argument('--passive-rates', type=Path,
                   default=Path('.local/gegi-reconstruction-v1/passive-source-dec01/material-rates/passive-rates.json'))
    p.add_argument('--rate-table', type=Path, action='append')
    args = p.parse_args()
    if args.rate_table is None:
        args.rate_table = [PROBE/'photon-rates.csv']+[PROBE/name/'photon-rates.csv' for name in
            ('observed-energy-rates', 'measured-second-site-rates', 'source-trial-rates',
             'empirical-first-scatter-rates', 'empirical-global-rates')]
    result = export(args)
    print(dict(source_mm=result['source_mm'], proposal_count=result['proposal_count'], histories=len(result['histories']),
               weight_summary=result['weight_summary'], elapsed_seconds=result['elapsed_seconds']), flush=True)


if __name__ == '__main__':
    main()
