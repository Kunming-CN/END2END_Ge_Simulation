"""Marginalize the unobserved exit azimuth at a sealed passive-chain recoil.

The detector sees the same deposits at all azimuths. Only the uncollided
survival from the final Ge scatter to the first world face changes. Use the
original outgoing energy key throughout, without recomputing it from rotated
floating point directions or repeating the directed calculation.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_passive_chain_geometry as geometry
import gegi_passive_chain_rates as rates
import gegi_study_artifacts as studies
import scenario_workflow as W


KIND = studies.PASSIVE_ESCAPE_ENERGY


def _rotations(axis, initial, count):
    """Periodic trapezoidal rule with the saved direction at phase zero."""
    parallel = axis*float(axis @ initial)
    transverse = initial-parallel
    quadrature = np.cross(axis, initial)
    yield initial
    for i in range(1, count):
        angle = math.tau*i/count
        yield parallel + math.cos(angle)*transverse + math.sin(angle)*quadrature


def _exit(paths, coefficients, point, u, energy):
    segment = paths.world_exit(point, u)
    row = dict(status=segment['status'], segment=segment, log_survival=None, missing_materials=[])
    if segment['status'] != 'known':
        return row
    terms = []
    for material, length in segment['paths_mm'].items():
        if not length or material == 'vacuum':
            continue
        rate = coefficients.rate_at(material, energy)
        if rate is None:
            row['missing_materials'].append(material)
        else:
            terms.append(rate.total_per_mm*length)
    if row['missing_materials']:
        row['status'] = 'unknown_missing_exact_material_rates'
    elif not all(math.isfinite(x) and x >= 0. for x in terms):
        row['status'] = 'unknown_attenuation'
    else:
        row['log_survival'] = -math.fsum(terms)
    return row


def _logmean(logs, count):
    peak = max(logs)
    return peak+math.log(math.fsum(math.exp(x-peak) for x in logs))-math.log(count)


def marginal(prepared, paths, coefficients, count):
    W.require(type(count) is int and count >= 1, 'Declare a positive azimuth quadrature order.')
    ev = prepared['evaluation']
    W.require(prepared['source_model'] in (studies.PASSIVE_ESCAPE_MODEL, studies.DIRECT_ESCAPE_MODEL) and
              prepared['branch'] == 'escape' and ev['status'] == 'computed' and
              ev['target_flags']['escape']['is_known'] and ev['legs'][-1]['end_vertex_index'] is None and
              ev['legs'][-1]['log_inverse_square_per_mm2'] is None,
              'Use a known directed escape density and its sealed uncollided final leg.')
    vertices = np.asarray(ev['vertices_mm'], float)
    # For a direct single-site escape the source itself starts the final incident leg.
    axis = vertices[-1]-np.asarray(ev['legs'][-2]['start_mm'], float)
    axis /= math.hypot(*axis)
    initial = np.asarray(ev['escape_direction'], float)
    initial /= math.hypot(*initial)
    final = ev['compton_vertices'][-1]
    energy = ev['escape_ledger']['escaped_photon_keV']
    saved = ev['legs'][-1]
    W.require(energy == saved['energy_keV'] == final['outgoing_keV'] > 0 and
              math.isclose(float(axis @ initial), final['scatter_cosine'], abs_tol=1e-12, rel_tol=0.)
              and saved['segment']['status'] == 'known' and saved['log_survival'] <= 0.,
              'Retain the directed energy, angle and saved first exit segment.')
    axial = not np.any(np.cross(axis, initial))
    rows = []
    for i, u in enumerate(_rotations(axis, initial, count)):
        if i == 0 or axial:
            row = dict(status='known', segment=saved['segment'], log_survival=saved['log_survival'],
                       missing_materials=[], reused_directed_exit=True)
            u = initial
        else:
            row = _exit(paths, coefficients, vertices[-1], u, energy)
            row['reused_directed_exit'] = False
        row.update(index=i, direction=u.tolist())
        rows.append(row)
    logs = [r['log_survival'] for r in rows if r['status'] == 'known']
    unknown = [r['index'] for r in rows if r['status'] != 'known']
    # dOmega = dphi dcos(theta), |dcos/dE_out| = m_e c^2 / E_out^2.
    # Each unknown contributes between zero and one survival, with weight 1/N.
    jacobian = ev['canonical_electron_rest_keV']/energy**2
    factors = [-math.log(4*math.pi), math.log(math.tau), math.log(jacobian)]
    for leg in ev['legs'][:-1]:
        factors.extend((leg['log_survival'], leg['log_inverse_square_per_mm2']))
    for vertex in ev['compton_vertices']:
        factors.extend((math.log(vertex['compton_rate_per_mm']), math.log(vertex['normalized_kn_per_sr'])))
    unattenuated = math.fsum(factors)
    log_low = _logmean(logs, count)
    log_high = _logmean(logs + [0.]*len(unknown), count)
    return dict(status='unknown_exit_contributions' if unknown else 'computed_fixed_azimuth_quadrature',
                outgoing_keV=energy, terminal_recoil_keV=final['deposited_energy_keV'],
                scatter_cosine=final['scatter_cosine'], incoming_axis=axis.tolist(),
                jacobian_per_keV=jacobian, azimuth_points=count, unknown_indices=unknown,
                known_points=len(logs), reused_exit_points=sum(r['reused_directed_exit'] for r in rows),
                log_survival_bounds=[log_low, log_high],
                log_density_bounds=[unattenuated+log_low, unattenuated+log_high],
                log_density_per_emitted_photon=None if unknown else unattenuated+log_low,
                density_unit=f"mm^(-{3*len(vertices)}) keV^(-1)", quadrature_error=None, rays=rows)


def run(declaration_path, output):
    declaration_path, output = Path(declaration_path).resolve(), Path(output).resolve()
    W.require(declaration_path.is_relative_to(W.ROOT) and output.is_relative_to(W.ROOT/'.local')
              and not output.exists(), 'Use a project declaration and a fresh local output.')
    binding = dict(ref=declaration_path.relative_to(W.ROOT).as_posix(), sha256=W.sha(declaration_path))
    read = studies._reader(W.ROOT)
    _, declaration = read(binding)
    W.require(declaration['kind'] == KIND+'_declaration' and
              set(declaration['directed_prepared']) == {'ref','sha256'} and declaration['directed_prepared']['sha256'],
              'Declare one fixed-energy exit quadrature bound to a sealed directed preparation.')
    path, prepared = read(declaration['directed_prepared'])
    config = dict(source_model=prepared['source_model'], source_points=[dict(source_mm=prepared['source_mm'])])
    W.require(studies._identity(W.ROOT, config, prepared, path, read) == 'bound' and
              prepared['kind'] == studies.PASSIVE_PHOTON_PREPARED and
              declaration['outgoing_keV'] == prepared['history']['ledger']['escaped_photon_keV'],
              'Bind the exact saved exit energy, source and passive-chain preparation.')
    paths = geometry.CanonicalMaterialPaths(W.ROOT, prepared['geometry'])
    coefficients = rates.ExactMaterialRates(W.ROOT, geometry_binding=prepared['geometry'],
        passive_receipts=prepared['passive_rates'], ge_table_bindings=prepared['ge_table_bindings'])
    W.require(paths.identity == prepared['geometry_identity'] and coefficients.identity == prepared['rate_identity'],
              'Retain the same geometry, rate tables, exact energy keys and material treatment.')
    result = marginal(prepared, paths, coefficients, declaration['azimuth_points'])
    result.update(kind=KIND, declaration=binding, directed_prepared=declaration['directed_prepared'],
        source_mm=prepared['source_mm'], source_id=prepared['source_id'], history_id=prepared['history']['history_id'],
        source_model=prepared['source_model'], incident_keV=prepared['incident_keV'],
        vertex_count=prepared['vertex_count'], source_sha256={'tools/'+Path(m.__file__).name: W.sha(m.__file__)
            for m in (geometry, rates, studies, W)} | {'tools/'+Path(__file__).name: W.sha(__file__)},
        software=dict(python=platform.python_version(), numpy=np.__version__),
        new_native=0, new_transport=0, new_adc=0, new_noise=0, new_random=0,
        scope='Fixed recoil, periodic uniform azimuth quadrature about the terminal incoming ray. '
              'The directed input supplies phase zero. Bounds cover unknown terms of this finite sum only. '
              'No quadrature accuracy, integral over energy, event reconstruction or source probability follows.')
    W.write(output, result, fresh=True)
    return {key: value for key, value in result.items() if key in
            ('status', 'known_points', 'azimuth_points', 'log_density_bounds', 'reused_exit_points')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.declaration, args.output), allow_nan=False))
