"""Read sealed passive-chain terminal voltages at one declared first-active clock.

Absorption is a point mass in outgoing energy. Each escape response is a
density per keV after integrating out its own exit azimuth. No implicit
energy bin, interpolation of native signals, onset prior or observed event.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import gegi_photon_chain_response as response
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND = studies.PASSIVE_TERMINAL_RESPONSE


def sample(root, declaration, read):
    parent, native, nodes = studies.terminal_inputs(root, declaration, read)
    times = declaration['sample_times_from_reference_ns']
    reference = declaration['reference_time_ns']
    onset = declaration['first_active_absolute_ns']
    rows, missing = [], []
    for i, node in enumerate(nodes):
        with response.ChainResponseReader(root, node['native'], native['native_response_identity'],
                                          native['native_channels']) as reader:
            receipt, mean = reader.sample(times, trigger_time_ns=reference,
                                          first_interaction_onset_absolute_ns=onset)
        if mean is None:
            missing.append(i)
        values = None if mean is None else mean.tolist()
        rows.append(dict(receipt=receipt, mean_V=values,
                         mean_json_sha256=None if mean is None else W.digest(values)))
    unknown = [i for i, n in enumerate(nodes) if n['log_density_per_emitted_photon'] is None]
    model = studies.DIRECT_TERMINAL_MODEL if parent['passive_mm'] is None else studies.PASSIVE_TERMINAL_MODEL
    return dict(kind=KIND, source_model=model, source_mm=parent['source_mm'],
        source_id=parent['source_id'], incident_keV=parent['incident_keV'], vertex_count=parent['vertex_count'],
        first_active_absolute_ns=onset, reference_time_ns=reference, sample_times_from_reference_ns=times,
        full_shape=[34, len(times)], channel_ids=[c['id'] for c in native['native_channels']],
        nodes=nodes, responses=rows, unknown_response_indices=missing, unknown_density_indices=unknown,
        status='unknown_terminal_terms' if missing or unknown else 'available_separate_terminal_responses',
        new_transport=0, new_native=0, new_adc=0, new_noise=0,
        source_sha256={'tools/'+Path(m.__file__).name: W.sha(m.__file__) for m in (response, studies, W)}
                      | {'tools/'+Path(__file__).name: W.sha(__file__)}, numpy_version=np.__version__,
        scope='Separate 34-channel analog means in V on the declared reference grid. First active onset '
              'is applied once. Node 0 is absorption, each other node is differential in outgoing keV. '
              'No assigned trigger, implicit energy weights, ADC likelihood, selection or source inference.')


def run(declaration_path, output):
    declaration_path, output = Path(declaration_path).resolve(), Path(output).resolve()
    W.require(declaration_path.is_relative_to(W.ROOT) and output.is_relative_to(W.ROOT/'.local')
              and not output.exists(), 'Use a project declaration and a fresh local terminal result.')
    item = dict(ref=declaration_path.relative_to(W.ROOT).as_posix(), sha256=W.sha(declaration_path))
    read = studies._reader(W.ROOT)
    _, declaration = read(item)
    result = sample(W.ROOT, declaration, read)
    result['declaration'] = item
    W.write(output, result, fresh=True)
    return {key: result[key] for key in ('status', 'full_shape', 'unknown_response_indices',
                                          'unknown_density_indices', 'new_native', 'new_adc', 'new_noise')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.declaration, args.output), allow_nan=False))
