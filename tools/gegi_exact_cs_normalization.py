"""Match the exact-Cs empirical kernel to the six previously declared source trials."""

import argparse
import hashlib
from pathlib import Path
import time

import numpy as np

import gegi_cached_empirical_normalization as cached
import gegi_candidate_trial_curve_bank as bank
import gegi_empirical_topology_normalization as empirical
import scenario_workflow as W


INCIDENT_KEV = 661.657


def six_point_grid(plan, parent_sha):
    radii, directions = (0,12,24), (0,48)
    original = plan['trial_grid']
    grid = dict(origin_mm=original['origin_mm'],radii_mm=[original['radii_mm'][i] for i in radii],
                unit_vectors=[original['unit_vectors'][i] for i in directions])
    positions = ((np.asarray(grid['radii_mm'])[:,None,None]*grid['unit_vectors'])+grid['origin_mm']).reshape(-1,3)
    W.require(np.array_equal(positions,np.asarray([p['source_mm'] for p in plan['selected_trials']])),
              'The exact-Cs acceptance uses the six original declared trials without source truth')
    return dict(kind='gegi_empirical_source_grid_v1',parent_trial_plan_sha256=parent_sha,
                original_radial_indices=list(radii),original_direction_indices=list(directions),
                sigma_first_keV=plan['sigma_first_keV'],sigma_second_keV=plan['sigma_second_keV'],trial_grid=grid), positions


def run(probe, kernel_file, support_file, grid_output, output):
    W.require(not output.exists() and not grid_output.exists(),'Select fresh exact-Cs normalization/grid outputs')
    started = time.perf_counter()
    _, plan, basis, original, crystal, _ = bank.setup(probe/'measured-response-plan.json',
        probe/'source-trial-response-plan.json',probe,probe/'source-trial-rates')
    kernel, support = W.read(kernel_file), W.read(support_file)
    rates, extensions = empirical.merge_rates(probe,basis,original,W.read(probe/'first-scatter-global-support.json'))
    W.require(kernel['incident_energies_keV'] == [INCIDENT_KEV] and support['kernel_sha256'] == W.sha(kernel_file)
              and support['base_rate_basis'] == basis and support['rate_extensions'] == extensions
              and support['initialized_coefficient_support_keV'] == [min(rates),max(rates)]
              and all(not gaps for branch in support['coefficient_gaps'].values() for gaps in branch.values()),
              'Use the exact-Cs kernel and its matching complete initialized coefficient support')
    old_recipe = W.read(probe/'cached-empirical-normalization-full.json')['recipe']
    powers, seeds = old_recipe['sample_powers'],old_recipe['seeds']
    grid, positions = six_point_grid(plan,W.sha(probe/'source-trial-response-plan.json'))
    cached.write(grid_output,grid)
    prep_start = time.perf_counter()
    streams = cached.prepare_streams(kernel,[INCIDENT_KEV],powers,seeds,rates)
    prep_seconds = time.perf_counter()-prep_start
    W.require({str(seed):hashlib.sha256(u.astype('<f8').tobytes()).hexdigest() for seed,u,_ in streams} ==
              old_recipe['stream_sha256'],'Reuse the declared four independent Sobol geometry/atom streams')
    normals, offsets = crystal
    points = []
    for i,p in enumerate(positions):
        margin = float(np.min(offsets-normals@p))
        region = 'outside_ge' if margin < -1e-9 else 'ge_boundary' if margin <= 1e-9 else 'inside_ge'
        points.append(dict(grid_index=i,radial_index=i//2,direction_index=i%2,source_mm=p.tolist(),source_region=region))
    cases = [cached.evaluate_point(crystal,p,streams,powers) for p in points]
    W.require(all(item['uninitialized_exit_mass_analytic_upper_bound'] == 0.
                  for case in cases for line in case['lines'] for seed in line['seed_results'] for item in seed['estimates']),
              'No sampled exact-Cs topology mass may be discarded for missing coefficients')
    recipe = dict(kind=cached.KIND,inputs_sha256=dict(kernel=W.sha(kernel_file),support=W.sha(support_file)),
        source_sha256={Path(p).name:W.sha(p) for p in (__file__,cached.__file__,empirical.__file__,empirical.ideal_shared.__file__)},
        base_rate_basis=basis,rate_extensions=extensions,coefficient_support_keV=[min(rates),max(rates)],
        trial_grid_sha256=W.sha(grid_output),line_energies_keV=[INCIDENT_KEV],unsupported=[],
        historical_662_keV='Separate retained kernel; not substituted into this exact-line measure.',
        native_first_scatter_electron_rest_keV=support['native_first_scatter_electron_rest_keV'],
        canonical_second_scatter_electron_rest_keV=support['free_second_scatter_electron_rest_keV'],
        seeds=seeds,sample_powers=powers,software=bank.software(),stream_sha256=old_recipe['stream_sha256'],
        measure=old_recipe['measure'])
    result = dict(kind=cached.KIND,recipe=recipe,normalization_cases=cases,cache_preparation_calls=len(streams),
        cache_preparation_seconds=prep_seconds,elapsed_seconds=time.perf_counter()-started,
        scope='Exactly six previously declared trial points. Matching ideal photon topology masses; no ADC selection '
              'normalization or source truth. Continuous inference evaluates the same normalizer at new source points.')
    cached.write(output,result)
    print(dict(normalizer_sha256=W.sha(output),grid_sha256=W.sha(grid_output),points=len(cases),
               exact_incident_keV=INCIDENT_KEV,elapsed_seconds=result['elapsed_seconds']),flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('probe','kernel','support','grid-output','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    run(args.probe,args.kernel,args.support,args.grid_output,args.output)
