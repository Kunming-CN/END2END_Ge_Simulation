"""Explicit competing-terminal integral for one measured full ADC context.

At a fixed incident path and first-active onset, add absorption once and
integrate escape over outgoing energy. Multiply the same scaled pre evidence
into both terms at every node. No new transport, native or physical sampling.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

import gegi_photon_chain_adc as adc
import gegi_photon_chain_integral_runner as shared
import gegi_photon_chain_response as response
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND = studies.PASSIVE_TERMINAL_INTEGRAL


def _logsum(terms):
    finite = [v for v in terms if v is not None]
    if not finite:
        return None
    largest = max(finite)
    return largest + math.log(math.fsum(math.exp(t-largest) for t in finite))


def _interval(node, width, conditional, m, selected, unknown):
    """Bounds complete unknown terms only, not integration or sampling error."""
    low, high = node['log_density_bounds']
    W.require(math.isfinite(high) and ((low is None and node['log_density_per_emitted_photon'] is None)
              or (low is not None and math.isfinite(low) and low <= high)) and
              0 <= selected <= selected+unknown <= m and m > 0,
              'Keep the original density bounds, selected and unknown counts, and noise denominator.')
    pre = conditional['pre_evidence']
    out = dict(branch=node['branch'], outgoing_keV=node['outgoing_keV'], width_keV=width,
               selected=selected, unknown=unknown, declared_draws=m, log_scaled_pre_evidence=None,
               log_numerator=[None, None], log_selection=[None, None], pre_available=False,
               numerator_unknown=True, selection_unknown=True)
    if pre['status'] != 'available_saved_pre_evidence':
        # D_scaled is not a probability and cannot be bounded above by one.
        return out
    d = pre['log_scaled_evidence']
    W.require(math.isfinite(d), 'Keep the finite scaled evidence of every original pre frame.')
    scale = d if width is None else math.fsum([d, math.log(width)])
    lo, hi = None if low is None else math.fsum([low, scale]), math.fsum([high, scale])
    uncertain = node['log_density_per_emitted_photon'] is None
    out.update(pre_available=True, log_scaled_pre_evidence=d)
    if conditional['status'] == 'completed':
        logp = conditional['log_probability']
        W.require(math.isfinite(logp) and logp <= 0., 'Expected the full conditional ADC log probability.')
        out.update(log_numerator=[None if lo is None else lo+logp, hi+logp], numerator_unknown=uncertain)
    else:
        out['log_numerator'] = [None, hi]
    out.update(log_selection=[None if not selected or lo is None else lo+math.log(selected/m),
                              None if not (selected+unknown) else hi+math.log((selected+unknown)/m)],
               selection_unknown=bool(unknown or (uncertain and selected)))
    return out


def summarize(rows):
    """Sum in physical units. Quadrature nodes and azimuths are not events."""
    unavailable = [i for i, r in enumerate(rows) if not r['pre_available']]
    result = dict(unbounded_pre_indices=unavailable, log_ratio=None, ratio_available=False,
                  convergence='numerically_unresolved', energy_quadrature_error=None,
                  azimuth_quadrature_error=None, selection_mcse=None)
    for lane in ('numerator', 'selection'):
        result[lane+'_unknown_indices'] = [i for i, r in enumerate(rows) if r[lane+'_unknown']]
        result['log_'+lane+'_bounds'] = [_logsum(r['log_'+lane][0] for r in rows),
            None if unavailable else _logsum(r['log_'+lane][1] for r in rows)]
    a, b = result['log_numerator_bounds'][0], result['log_selection_bounds'][0]
    if result['numerator_unknown_indices'] or result['selection_unknown_indices']:
        result['status'] = 'unknown_terminal_contributions'
    elif b is None:
        result['status'] = 'empty_sampled_selection'
    elif a is None:
        result['status'] = 'empty_numerator'
    else:
        result.update(status='finite_terminal_estimate_unresolved', log_ratio=a-b, ratio_available=True)
    return result


def _selection(folder, basis, conditional, context, selector, anchor, mean, m, batch_size):
    """Save the actual noise packet before accepting any replayable anchor decision."""
    from gegi_full_context_selection_mass import anchor_event

    if mean is None:
        return None, [], 0, m
    path = folder/'noise.npz'
    seed = basis['noise_seed']
    if not path.exists():
        draw = context.draw(count=m, seed=seed, batch_size=batch_size)
        arrays = {k: draw.pop(k) for k in ('codes', 'analog_V', 'pre_means_V') if draw.get(k) is not None}
        W.require('codes' in arrays, 'Conditional draws must retain all original ADC codes.')
        shared.save_npz(path, dict(bindings=basis, draw=draw), **arrays)
    with np.load(path, allow_pickle=False) as data:
        metadata = json.loads(data['metadata_utf8'].tobytes())
        codes = data['codes'].copy()
    draw = metadata['draw']
    W.require(metadata['bindings'] == basis and draw['conditioning'] == conditional['conditioning'] and
              draw['seed'] == seed and draw['count'] == m and codes.shape == (m, *mean.shape),
              'Retain the exact terminal response, pre partition, noise stream and denominator.')
    noise = shared.binding(W.ROOT, path)
    decisions, selected, unknown = [], 0, 0
    for j, code in enumerate(codes):
        target = folder/'decisions'/f'{j}.json'
        if not target.exists():
            decision = selector.evaluate(code)
            shared.save(target, dict(bindings=basis, noise=noise, ordinal=j, anchor_index=anchor,
                                    decision=decision, selected=anchor_event(decision, anchor)))
        row = W.read(target)
        W.require(row['bindings'] == basis and row['noise'] == noise and row['ordinal'] == j and
                  row['anchor_index'] == anchor and (row['selected'] is None or type(row['selected']) is bool),
                  'A retained fixed-anchor decision changed its node, index, clock or noise.')
        decisions.append(shared.binding(W.ROOT, target))
        selected += row['selected'] is True
        unknown += row['selected'] is None
    return noise, decisions, selected, unknown


def _parent_anchor(spec, admission, files):
    """Reuse only the actual archived ADC window and its admission, independent of the old parent law."""
    from contextlib import closing
    import gegi_candidate_storage as candidates

    target = admission['common_target']
    saved = target['observation']
    frames = target['conditioning_frame_definition']
    tid = spec['original_trigger_id']
    root = W.ROOT
    def bound(item):
        return adc._bound(root, item, files)

    full = W.read(bound(spec['full_context_prepared']))
    plan = W.read(bound(admission['original_native_channel_plan']))
    W.require(admission['common_target_sha256'] == W.digest(target) and
              tid == saved['original_trigger_id'] == admission['original_trigger_id'] and
              tid in saved['selected_original_trigger_ids'] == admission['selected_original_trigger_ids'] and
              saved['archive'] == admission['archive'] == full['original_archive'] and
              saved['observed'] == admission['observed'] and saved['observed'] in admission['input_bindings'] and
              spec['full_context_prepared'] == saved['full_context_prepared'] == admission['full_context_prepared'] and
              saved['reference'] == admission['observation_reference'] and
              saved['reference']['original_trigger_id'] == full['original_trigger_id'] and
              spec['onset_support_ns'] == frames['onset_support_ns'] == full['onset_support_ns'] and
              admission['original_native_channel_plan'] in full['input_bindings'] and
              plan['native_channels'] == target['native_channels'] == admission['native_channels'] and
              plan['native_response_identity'] == full['native_response_identity'] ==
              target['native_response_identity'] == admission['native_response_identity'] and
              target['selection_event'] == admission['selection_event'],
              'Retain the actual selected ID, independently bound native reference and saved pre-frame partition.')
    archive = bound(saved['archive'])
    event = candidates.load_candidate(archive, tid)
    metadata = event['context']
    with closing(candidates._open_readonly(archive)) as db:
        hashes = db.execute('SELECT adc_sha256,record_sha256 FROM triggers WHERE trigger_id=?', (tid,)).fetchone()
    with np.load(bound(saved['observed']), allow_pickle=False) as arrays:
        codes, times = arrays['codes'].copy(), arrays['times_ns'].copy()
    clock = np.arange(metadata['first_sample_index'], metadata['stop_sample_index'])*metadata['sample_period_ns']
    absolute = clock + metadata['adc_phase_ns']
    pre = np.flatnonzero(times < spec['onset_support_ns'][0])
    anchor = admission['selection_event']['anchor_index']
    W.require(event['decision'] == 'candidate' and event['trigger_time_ns'] == saved['trigger_time_ns'] ==
              anchor*metadata['sample_period_ns']+metadata['adc_phase_ns'] and
              hashes is not None and list(hashes) == [saved['original_archive_adc_sha256'], saved['original_archive_record_sha256']]
              and np.array_equal(codes, metadata['adc_codes']) and list(codes.shape) == saved['full_shape'] and
              codes.shape == (34, len(times)) and np.array_equal(times, absolute-event['trigger_time_ns']) and
              times.tolist() == saved['sample_time_from_trigger_ns'] and len(pre) >= 2 and
              pre.tolist() == frames['pre_indices'] and times[pre].tolist() == frames['pre_times_from_actual_trigger_ns'],
              'Use the actual all-channel original ADC window, clock, anchor and pre frames without a fitted interaction.')
    metadata['adc_codes'] = codes.tolist()
    identity = dict(saved, anchor_index=anchor, pre_indices=pre.tolist(), context_metadata_sha256=W.digest(metadata),
                    native_response_identity=plan['native_response_identity'], native_channels=plan['native_channels'],
                    admission_role='Saved original ADC and anchor only. No old parent onset, waveform, prior, score or denominator.')
    identity['sample_times_from_trigger_ns'] = identity.pop('sample_time_from_trigger_ns')
    return identity, metadata, codes, times


def observation(spec):
    """Load one admitted window. This entry point does not score data or evaluate the selector."""
    files = {}
    admission = W.read(adc._bound(W.ROOT, spec['anchor_admission'], files))
    kind = admission['kind']
    sources = ['gegi_conditional_adc_selector.py', 'gegi_full_context_selection_mass.py',
               'gegi_pulse_stream.py', 'gegi_digital_readout.py']
    if kind == 'gegi_finite_parent_history_evaluation_v1':
        obs, metadata, _, times = _parent_anchor(spec, admission, files)
    else:
        W.require(kind == 'gegi_full_context_anchor_selection_mass_v1', 'Use a supported original-anchor admission.')
        obs, metadata, _, times = adc._observation(W.ROOT, spec, files)
        W.require(admission['measurement_contract'] == obs['original_measurement_contract'],
                  'Use the actual original conditioning frames and ADC contract.')
        sources.extend(['gegi_dual_source.py', 'gegi_event_energy.py', 'gegi_digital_pairs.py'])
    event = admission['selection_event']
    W.require(event['kind'] == 'fixed_original_trigger_anchor' and event['original_observed_passes'] is True and
              event['anchor_index'] == obs['anchor_index'] and admission['original_trigger_id'] == spec['original_trigger_id'] and
              spec['full_context_prepared'] in admission['input_bindings'] and obs['archive'] in admission['input_bindings']
              and all(admission['source_sha256']['tools/'+name] == W.sha(W.ROOT/'tools'/name) for name in sources),
              'Reuse only the same observed-anchor admission, selector, archive and original codes.')
    return obs, metadata, times, files


def clock(declaration_path):
    """Expose the exact readout grid before an independently specified terminal calculation."""
    path = Path(declaration_path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Use a project-local reference to a saved admission.')
    spec = W.read(path)
    obs, _, times, _ = observation(spec)
    return dict(original_trigger_id=obs['original_trigger_id'], anchor_index=obs['anchor_index'],
        reference_time_ns=obs['trigger_time_ns'], sample_times_from_reference_ns=times.tolist(),
        full_shape=obs['full_shape'], pre_indices=obs['pre_indices'], anchor_admission=spec['anchor_admission'],
        original_archive_adc_sha256=obs['original_archive_adc_sha256'],
        scope='Read-only ADC clock. No source, branch, order, onset or measured interaction supplied.')


def run(declaration_path, output):
    from gegi_conditional_adc_selector import ConditionalSelector

    root = W.ROOT
    declaration_path, output = Path(declaration_path).resolve(), Path(output).resolve()
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local') and
              output != root/'.local', 'Use a declared local terminal calculation in this project.')
    binding = shared.binding(root, declaration_path)
    read = studies._reader(root)
    _, spec = read(binding)
    path, terminal = read(spec['terminal_result'])
    config = dict(source_model=terminal['source_model'], source_points=[dict(source_mm=terminal['source_mm'])])
    W.require(spec['kind'] == KIND+'_declaration' and spec['terminal_result']['sha256'] and
              terminal['kind'] == studies.PASSIVE_TERMINAL_RESPONSE and
              studies._identity(root, config, terminal, path, read) == 'bound',
              'Supply the saved common-clock terminal result with its exact reference and SHA256.')
    nodes = terminal['nodes']
    widths = studies.terminal_widths(spec, nodes, read)
    m, seeds = spec['draws_per_node'], spec['noise_seeds']
    orders, tolerance = spec['quadrature_orders'], spec['quadrature_log_tolerance']
    batch_size = spec.get('noise_batch_size', 256)
    W.require(all(type(n) is int and n > 0 for n in (spec['original_trigger_id'], m, batch_size)) and
              len(seeds) == len(set(seeds)) == len(nodes) and all(type(s) is int and 0 <= s < 2**64 for s in seeds)
              and len(orders) >= 2 and all(type(n) is int and n > 0 for n in orders) and
              all(a < b for a, b in zip(orders, orders[1:])) and response._finite(tolerance) and tolerance > 0,
              'Declare the original ID, increasing pre orders, tolerance, M and one distinct uint64 seed per node.')
    obs, metadata, times, files = observation(spec)
    anchor = obs['anchor_index']
    modules = shared.sources(root)
    modules.update({'tools/'+Path(__file__).name: W.sha(__file__),
                    'tools/gegi_study_artifacts.py': W.sha(studies.__file__)})
    W.require(obs['trigger_time_ns'] == terminal['reference_time_ns'] and
              times.tolist() == terminal['sample_times_from_reference_ns'],
              'Use the actual original reference time and uncropped ADC clock.')
    selector = ConditionalSelector(metadata, obs['native_channels'])
    W.require(selector.clock.sample_time_ns(anchor) == terminal['reference_time_ns'],
              'The saved trigger must retain its exact clock sample.')
    for rec in terminal['responses']:
        receipt = rec['receipt']
        W.require(receipt['identity']['native_response_identity'] == obs['native_response_identity'] and
                  receipt['identity']['channels'] == obs['native_channels'] and
                  all(receipt['source_sha256'][k] == modules[k] for k in
                      ('tools/gegi_photon_chain_response.py', 'tools/gegi_pulse_stream.py', 'tools/gegi_digital_readout.py')),
                  'Retain the same native calibration, pulse model, digitizer and all 34 channels.')
    plan = dict(kind=KIND+'_plan', declaration=binding, observation=obs, input_bindings=list(files.values()),
                source_sha256=modules, numpy_version=np.__version__, widths_keV=widths)
    plan_path, complete = output/'plan.json', output/'COMPLETE.json'
    W.require(plan_path.exists() or not output.exists() or not any(output.iterdir()),
              'Preserve any different existing terminal calculation.')
    shared.save(plan_path, plan)
    plan_item = shared.binding(root, plan_path)
    if complete.exists():
        result = W.read(complete)
        W.require(result['plan'] == plan_item, 'Completed terminal calculation uses another plan.')
        for item in result['artifacts']:
            shared.bound(root, item)
        return result['summary']
    rows, artifacts = [], []
    for i, (node, rec, width, seed) in enumerate(zip(nodes, terminal['responses'], widths, seeds, strict=True)):
        folder = output/'nodes'/str(i)
        basis = dict(plan=plan_item, node_index=i, native=node['native'], energy_result=node['energy_result'],
                     noise_seed=seed, original_trigger_id=spec['original_trigger_id'])
        mean = None if rec['mean_V'] is None else np.asarray(rec['mean_V'], dtype=float)
        context = response.ChainHistoryContext(rec['receipt'], mean, metadata,
            onset_support_ns=spec['onset_support_ns'], quadrature_orders=tuple(orders),
            quadrature_log_tolerance=tolerance)
        factor = folder/'conditional.json'
        if not factor.exists():
            shared.save(factor, dict(bindings=basis, conditional=context.log_likelihood()))
        stored = W.read(factor)
        conditional = stored['conditional']
        W.require(stored['bindings'] == basis and conditional['conditioning'] == context.contract,
                  'Pair each saved conditional factor with this exact node and its original pre codes.')
        noise, decisions, k, u = _selection(folder, basis, conditional, context, selector, anchor, mean, m, batch_size)
        row = _interval(node, width, conditional, m, k, u)
        row.update(bindings=basis, conditional=shared.binding(root, factor), noise=noise, decisions=decisions)
        rows.append(row)
        artifacts.extend([row['conditional']] + ([noise] if noise else []) + decisions)
    result = dict(kind=KIND, declaration=binding, plan=plan_item, terminal_result=spec['terminal_result'],
        anchor_admission=spec['anchor_admission'], anchor_index=anchor, original_trigger_id=spec['original_trigger_id'],
        source_model=terminal['source_model'], source_mm=terminal['source_mm'], source_id=terminal['source_id'],
        rows=rows, summary=summarize(rows), artifacts=artifacts, new_native=0, new_transport=0,
        scope='Fixed incident path and onset only. Absorption plus a declared tagged energy partition of escape. '
              'Both joint sums retain pre evidence. Null lower logs denote empty sums, null upper logs with '
              'unavailable pre evidence are unbounded. Bounds cover missing terms of the finite estimator only. '
              'No angular or energy accuracy, selection precision, source position or interval coverage follows.')
    result['status'] = result['summary']['status']
    shared.save(complete, result)
    return result['summary']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--clock-only', action='store_true')
    mode.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = clock(args.declaration) if args.clock_only else run(args.declaration, args.output)
    print(json.dumps(result, allow_nan=False))
