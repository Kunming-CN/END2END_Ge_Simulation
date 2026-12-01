"""Capture or recover the exact Cs native kernel without replacing historical 662 keV."""

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import time


INCIDENT_KEV = 661.657
SEEDS = (261121661, 261122661)
COUNTS = (10000, 1000)
PARENT_CPP_SHA256 = '387683e970a368606f567ba5cc02442affb4b99a1f5a0955430af23bb6327df6'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, result):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, separators=(',', ':'), sort_keys=True, allow_nan=False)
        stream.write('\n')


def derived_source(original, *, historical_count_check=False):
    substitutions = (
        ('    const auto start = std::chrono::steady_clock::now();\n', ''),
        ('std::array<double,3> energies = {662.0,1173.228,1332.492};',
         'std::array<double,1> energies = {661.657};'),
        ('std::array<std::array<long,3>,2> seeds = {{{261022662,261023173,261023332},\n'
         '                                                  {261024662,261025173,261025332}}};',
         'std::array<std::array<long,1>,2> seeds = {{{261121661}, {261122661}}};'),
        ('for (int eindex=0; eindex<3; ++eindex)', 'for (int eindex=0; eindex<1; ++eindex)'),
        ('          if (count >= 33000 || std::chrono::duration<double>(\n'
         '              std::chrono::steady_clock::now()-start).count() > 120.)\n'
         '            throw std::runtime_error("Native sampler exceeded fixed count/time bound");\n', ''),
    )
    for before, after in substitutions:
        if original.count(before) != 1:
            raise ValueError('The pinned sampler declaration no longer matches')
        original = original.replace(before, after, 1)
    if not historical_count_check:
        original = original.replace('count!=33000', 'count!=11000', 1)
    return original


def child(command, destination, prefix):
    before = time.perf_counter()
    with (destination/(prefix+'-stdout.log')).open('xb') as out, (destination/(prefix+'-stderr.log')).open('xb') as err:
        proc = subprocess.Popen(command, stdout=out, stderr=err)
        pid, status, usage = os.wait4(proc.pid, 0)
        proc.returncode = os.waitstatus_to_exitcode(status)
    receipt = dict(command=command, pid=pid, returncode=proc.returncode,
                   wall_seconds=time.perf_counter()-before, peak_child_rss_bytes=usage.ru_maxrss*1024)
    write(destination/(prefix+'-resources.json'), receipt)
    print(dict(stage=prefix, **{k:receipt[k] for k in ('pid','returncode','wall_seconds','peak_child_rss_bytes')}), flush=True)
    if proc.returncode:
        raise RuntimeError('Native single-scatter child failed, with resources and logs retained')
    return receipt


def capture(archive, output, available):
    root = Path(__file__).resolve().parents[1]
    request, complete, build = (load(archive/name) for name in
        ('request.json', 'COMPLETE.json', 'build-01/BUILD.json'))
    original = root/'tools/gegi_native_compton_sampler.cc'
    old_binary = archive/'build-01/native-compton-sampler'
    old_hashes = dict(request=sha(archive/'request.json'), completion=sha(archive/'COMPLETE.json'),
                      build=sha(archive/'build-01/BUILD.json'), binary=sha(old_binary), cpp=sha(original))
    if (old_hashes['request'] != complete['request_sha256'] or old_hashes['build'] != complete['build_sha256']
            or old_hashes['binary'] != build['executable_sha256'] or old_hashes['cpp'] != PARENT_CPP_SHA256
            or any(seed in {*request['seeds'][0], *request['seeds'][1]} for seed in SEEDS)):
        raise ValueError('The archived native sampler or independent seed binding differs')
    prefix = Path(request['runtime_prefix'])
    if (sha(prefix/'lib/libG4processes.so') != request['native_process_library_sha256'] or any(
            sha(prefix/'include/Geant4'/name) != digest for name,digest in request['native_header_sha256'].items())
            or any(sha(path) != digest for path,digest in request['data_sha256'].items())):
        raise ValueError('Reuse the pinned Geant4 headers, process library and data')
    output.mkdir(exist_ok=False)
    source = output/'native-exact-cs.cc'
    with source.open('xb') as stream:
        stream.write(derived_source(original.read_text(encoding='utf-8')).encode('utf-8'))
    prepared = dict(kind='gegi_exact_cs_native_request_v1', incident_keV=INCIDENT_KEV, model_counts=list(COUNTS),
                    seeds=list(SEEDS), archive_sha256=old_hashes, derived_cpp_sha256=sha(source),
                    compiler=request['compiler'], native_data_version=request['dataset_version'],
                    prelaunch_windows_available_physical_bytes=available, driver_sha256=sha(__file__),
                    holdout='sample_index mod 5 == 0 within each model; all other indices development',
                    scope='Same native single-scatter Geant4 model and manual Ge material couple. No acquisition, tracking or ADC.')
    write(output/'request.json', prepared)
    executable = output/'native-exact-cs'
    child([request['compiler'], *request['cflags'], '-O2', str(source), '-o', str(executable), *request['libs']], output, 'compile')
    results = output/'results'
    results.mkdir()
    child([str(executable), str(results)], output, 'sample')
    write(output/'capture.json', dict(request_sha256=sha(output/'request.json'),
          compiler_resources_sha256=sha(output/'compile-resources.json'), sample_resources_sha256=sha(output/'sample-resources.json'),
          binary_sha256=sha(executable), samples_sha256=sha(results/'samples.csv'), native_sha256=sha(results/'native.json')))


def checked_samples(source_file):
    """Require the original complete identity census and both physical controls."""
    samples = [[], []]
    invalid = []
    seen = [set(), set()]
    max_closure, max_free_error = 0., 0.
    with source_file.open(newline='') as stream:
        for row in csv.DictReader(stream):
            model, index = int(row['model_id']), int(row['sample_index'])
            if (model not in (0,1) or index in seen[model] or not 0 <= index < COUNTS[model]
                    or float(row['E0_keV']) != INCIDENT_KEV or int(row['energy_index']) != 0
                    or int(row['seed']) != SEEDS[model]):
                raise ValueError('The exact Cs energy or archived sample identity differs')
            seen[model].add(index)
            if row['status'] != 'sampled':
                invalid.append(row)
                continue
            c, e, inverse, closure = (float(row[n]) for n in ('cos_true','Eout_keV','cos_free_native_mass','closure_keV'))
            if not (-1 <= c <= 1 and 0 < e <= INCIDENT_KEV and math.isfinite(inverse) and abs(closure) <= 1e-9):
                invalid.append(row)
                continue
            max_closure = max(max_closure, abs(closure))
            if model == 1:
                max_free_error = max(max_free_error, abs(c-inverse))
            samples[model].append((index, c, e, not -1 <= inverse <= 1))
    missing = [sorted(set(range(n))-indices) for n,indices in zip(COUNTS,seen,strict=True)]
    if invalid or any(missing) or max_free_error > 1e-12:
        raise ValueError('Exact-Cs output has invalid/missing samples or a failed free-electron control')
    return samples, max_closure, max_free_error


def recover(archive, output):
    """Accept complete raw rows after the known obsolete final-count assertion.

    This does not relabel the failed native execution as successful or rerun it.
    The source and original error identify the sole post-output failure; a new
    receipt independently checks all original samples before exposing them.
    """
    import gegi_compton_energy_kernel as kernel
    kernel.load_archive(archive)
    root = Path(__file__).resolve().parents[1]
    original = root/'tools/gegi_native_compton_sampler.cc'
    request = load(output/'request.json')
    compiled, sampled = (load(output/(name+'-resources.json')) for name in ('compile','sample'))
    source = output/'native-exact-cs.cc'
    expected = derived_source(original.read_text(encoding='utf-8'), historical_count_check=True).encode('utf-8')
    prior = dict(request=sha(archive/'request.json'), completion=sha(archive/'COMPLETE.json'),
                 build=sha(archive/'build-01/BUILD.json'), binary=sha(archive/'build-01/native-compton-sampler'),
                 cpp=sha(original))
    if (sha(original) != PARENT_CPP_SHA256 or request['archive_sha256'] != prior
            or source.read_bytes() != expected or sha(source) != request['derived_cpp_sha256']
            or request['incident_keV'] != INCIDENT_KEV or request['seeds'] != list(SEEDS)
            or request['model_counts'] != list(COUNTS) or compiled['returncode'] != 0 or sampled['returncode'] != 2
            or (output/'sample-stderr.log').read_text() != 'Incomplete native CSV output\n'
            or load(output/'results/native.json') != load(archive/'results/native.json')):
        raise ValueError('Recovery applies only to the preserved complete-output final-count failure')
    samples, closure, free_error = checked_samples(output/'results/samples.csv')
    write(output/'capture.json', dict(kind='gegi_exact_cs_recovered_capture_v1',
          status='independently_verified_complete_samples_after_native_final_count_failure',
          original_native_returncode=sampled['returncode'], sample_counts=[len(s) for s in samples],
          failure='Final native assertion retained 33000 instead of the configured single-line 11000 rows.',
          max_abs_energy_closure_keV=closure, max_free_control_cosine_error=free_error,
          request_sha256=sha(output/'request.json'), compiler_resources_sha256=sha(output/'compile-resources.json'),
          sample_resources_sha256=sha(output/'sample-resources.json'),
          preserved_failure_sha256=sha(output/'sample-stderr.log'), binary_sha256=sha(output/'native-exact-cs'),
          derived_cpp_sha256=sha(source), samples_sha256=sha(output/'results/samples.csv'),
          native_sha256=sha(output/'results/native.json'), recovery_producer_sha256=sha(__file__),
          new_native_samples=0))


def build_kernel(samples, meta):
    import numpy as np
    import gegi_compton_energy_kernel as kernel
    import gegi_empirical_compton_joint as joint
    import gegi_empirical_energy_support as support
    edges = np.linspace(-1., 1., 17)
    livermore, free = [kernel.separated_samples(s, edges) for s in samples]
    development_counts = [sum(len(a) for a,_ in bins) for bins in (livermore,free)]
    first_mass = meta['native_electron_rest_keV']
    groups = dict(incident_keV=INCIDENT_KEV, livermore_bins=[], free_klein_nishina_control_bins=[])
    receipt = dict(kind='gegi_exact_cs_native_compton_kernel_v1', incident_energies_keV=[INCIDENT_KEV],
                   native_metadata=meta, cosine_bin_edges=edges.tolist(), cosine_bin_centers=((edges[:-1]+edges[1:])/2).tolist(),
                   incident_groups=[groups], explicit_unrepresented_incident_energies_keV=[],
                   sample_counts=[len(s) for s in samples], development_counts=development_counts,
                   heldout_counts=[len(s)-n for s,n in zip(samples,development_counts,strict=True)],
                   split='Holdout sample_index mod 5 == 0 within each model; all other indices development.',
                   native_seed_by_model_and_energy=[[seed] for seed in SEEDS],
                   historical_662_keV='Distinct line; neither replaced nor included in this exact-Cs kernel.')
    for j, ((training, test), (free_train, free_test)) in enumerate(zip(livermore, free, strict=True)):
        atoms = [kernel.residual_atom(e, kernel.free_outgoing(INCIDENT_KEV, c, first_mass), INCIDENT_KEV)
                 for _,c,e,_ in training]
        groups['livermore_bins'].append(dict(bin_index=j, development_sample_indices=[r[0] for r in training],
                            heldout_sample_indices=[r[0] for r in test], development_residual_atoms=atoms,
                            development_angular_mass=len(training)/development_counts[0]))
        groups['free_klein_nishina_control_bins'].append(dict(bin_index=j, development_sample_indices=[r[0] for r in free_train],
                            heldout_sample_indices=[r[0] for r in free_test], development_angular_mass=len(free_train)/development_counts[1]))
    holdouts, joint_holdouts = [], []
    angular = joint.angular_model(receipt, INCIDENT_KEV)
    for b, (_,test) in zip(groups['livermore_bins'], livermore, strict=True):
        checks = kernel.heldout_predictions(receipt, INCIDENT_KEV, test)
        joint_checks = joint.energy_holdout(receipt, INCIDENT_KEV, test, angular)
        b['heldout_prediction'] = kernel.heldout_scores(checks, len(test))
        b['joint_heldout_prediction'] = kernel.heldout_scores(joint_checks, len(test))
        holdouts.extend(checks)
        joint_holdouts.extend(joint_checks)
    heldout_count = sum(len(t) for _,t in livermore)
    groups['heldout_prediction'] = kernel.heldout_scores(holdouts, heldout_count)
    groups['joint_heldout_prediction'] = kernel.heldout_scores(joint_holdouts, heldout_count)
    receipt['global_support'] = support.support(receipt, INCIDENT_KEV)
    receipt['source_sha256'] = {Path(module.__file__).name:sha(module.__file__)
                               for module in (kernel,joint,support)}
    return receipt


def assemble(archive, output):
    request, captured = (load(output/name) for name in ('request.json', 'capture.json'))
    source_file, meta_file = (output/'results'/n for n in ('samples.csv', 'native.json'))
    meta = load(meta_file)
    if (captured['request_sha256'] != sha(output/'request.json') or captured['samples_sha256'] != sha(source_file)
            or captured['native_sha256'] != sha(meta_file) or meta != load(archive/'results/native.json')
            or captured['binary_sha256'] != sha(output/'native-exact-cs')):
        raise ValueError('The actual sampler inputs and outputs must match the pinned native model')
    samples, max_closure, max_free_error = checked_samples(source_file)
    receipt = build_kernel(samples, meta)
    receipt.update(max_abs_energy_closure_keV=max_closure, max_free_control_cosine_error=max_free_error,
                   invalid_source_rows=[], missing_source_rows=[[],[]],
                   capture_sha256=sha(output/'capture.json'), parent_archive_sha256=request['archive_sha256'],
                   producer_sha256=sha(__file__), scope=request['scope'])
    write(output/'kernel.json', receipt)
    print(dict(rows=receipt['sample_counts'], development=receipt['development_counts'],
               heldout=receipt['incident_groups'][0]['joint_heldout_prediction'],
               kernel_sha256=sha(output/'kernel.json')), flush=True)


def coefficient_support(probe, output):
    """Bind exact-Cs global support to existing initialized material coefficients."""
    import gegi_candidate_trial_curve_bank as bank
    import gegi_empirical_topology_normalization as normalization
    import gegi_empirical_energy_support as support
    from gegi_photon_continuation import ELECTRON_REST_KEV
    _, _, basis, original, _, _ = bank.setup(probe/'measured-response-plan.json',
        probe/'source-trial-response-plan.json', probe, probe/'source-trial-rates')
    rates, bindings = normalization.merge_rates(probe, basis, original, load(probe/'first-scatter-global-support.json'))
    kernel = load(output/'kernel.json')
    line = support.support(kernel, INCIDENT_KEV)
    low, high = min(rates), max(rates)
    gaps = dict(incident=support.missing_ranges([[INCIDENT_KEV,INCIDENT_KEV]],low,high),
                intermediate=support.missing_ranges(line['outgoing_support_closure_keV'],low,high),
                second_outgoing=support.missing_ranges(line['second_outgoing_support_closure_keV'],low,high))
    if INCIDENT_KEV not in rates or any(ranges for branch in gaps.values() for ranges in branch.values()):
        raise ValueError('Exact-Cs empirical support needs additional initialized coefficient anchors')
    receipt = dict(kind='gegi_exact_cs_empirical_coefficient_support_v1', kernel_sha256=sha(output/'kernel.json'),
        base_rate_basis=basis, rate_extensions=bindings, initialized_coefficient_support_keV=[low,high],
        initialized_coefficient_count=len(rates), exact_incident_anchor_keV=INCIDENT_KEV,
        incident_rates_per_mm=vars(rates[INCIDENT_KEV]), global_support=line, coefficient_gaps=gaps,
        native_first_scatter_electron_rest_keV=kernel['native_metadata']['native_electron_rest_keV'],
        free_second_scatter_electron_rest_keV=ELECTRON_REST_KEV, source_sha256=sha(__file__),
        software=bank.software(),
        scope='Reuses exact initialized Cs coefficient and the full existing domain. No new native samples or '
              'coefficient queries. Candidate-specific escape curves and topology normalizers must use this kernel.')
    write(output/'coefficient-support.json', receipt)
    print(dict(coefficient_support_keV=[low,high], required_second_minimum_keV=line['second_backscatter_minimum_keV'],
               support_sha256=sha(output/'coefficient-support.json')), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=('capture', 'recover', 'assemble', 'support'))
    p.add_argument('--archive', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--available-bytes', type=int, default=0)
    p.add_argument('--probe', type=Path)
    a = p.parse_args()
    if a.mode == 'capture':
        capture(a.archive.resolve(), a.output.resolve(), a.available_bytes)
    elif a.mode == 'recover':
        recover(a.archive.resolve(), a.output.resolve())
    elif a.mode == 'assemble':
        assemble(a.archive, a.output)
    else:
        coefficient_support(a.probe, a.output)
