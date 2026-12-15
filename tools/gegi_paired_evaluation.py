"""Resume a three-view evaluation from the original paired stream schedule."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_interior_measurement as isolated
import gegi_interior_stream as stream
import gegi_measured_mark_range as marked
import gegi_paired_measurement as paired
import gegi_paired_range_comparison as comparison
import gegi_paired_stream as mirrored
import gegi_stream_mark_calibration as calibration
import gegi_stream_mark_range as continuous
import gegi_weighted_pose_reference as reference
import gegi_weighted_source_clock as clock
from gegi_paired_interior import W, bind, bound, read


def native(plan):
    path = bound(plan).with_name('COMPLETE.json')
    if not path.exists():
        print('Awaiting currents', plan['ref'], flush=True)
        return None
    result = bind(path)
    W.require(read(result)['plan'] == plan, 'Use the scheduled native result.')
    return result


def stage(folder, action, *args, **identity):
    """Reopen a sealed stage only for its original inputs."""
    path = folder/'COMPLETE.json'
    if not path.exists():
        print('Running', folder.name, flush=True)
        action(*args, folder)
    result = bind(path)
    data = read(result)
    W.require(all(data[key] == value for key, value in identity.items()),
              'Different saved inputs at '+result['ref'])
    return result


def run(schedule, folder):
    W.require(folder.is_relative_to(W.ROOT/'.local'), 'Keep the evaluation local.')
    left = read(read(schedule)['declaration'])
    pair = read(left['pair'])
    right = read(read(pair['right_clock'])['declaration'])
    W.require(left['right_clock'] == pair['right_clock'] and right['transport'] == pair['right']
              and left['plans']['ba'] == right['plans']['ba'], 'Keep the original paired clocks.')
    prepared = pair['continuous_preparation']
    arrivals = read(read(prepared)['declaration'])['arrivals']
    inputs = read(arrivals)['weighted_inputs']
    guided = native(read(inputs)['native_plan'])
    co = native(right['plans']['co'])
    ba = native(right['plans']['ba'])
    other = native(left['plans']['co'])
    cal = None
    if guided:
        attached = stage(folder/'clock', clock.attach, inputs, guided, weighted_inputs=inputs)
        W.require(read(attached)['stores'][clock.STORE] == guided, 'Keep the same weighted currents.')
        refs = stage(folder/'references', reference.acquire, arrivals, attached,
                     arrivals=arrivals, clock=attached)
        stage(folder/'rank', reference.compare, refs, reference=refs)
        cal = stage(folder/'calibration', calibration.assemble, prepared, refs,
                    prepared=prepared, weighted=refs)
    if not (co and ba):
        return
    measure = stage(folder/'measurement', isolated.reduce, pair['right'], co, ba,
                    transport=pair['right'], co_native=co, ba_native=ba)
    counts = stage(folder/'counts', isolated.evaluate, measure, measurement=measure)
    marks = stage(folder/'marked', marked.evaluate, pair['marked'], counts,
                  calibration=pair['marked'], count_fit=counts)
    stores = dict(co=co, ba=ba)
    recording = stage(folder/'stream', stream.run, pair['right_clock'], stores,
                      schedule=pair['right_clock'], native=stores)
    if cal:
        fit = stage(folder/'range', continuous.run, cal, recording, calibration=cal, recording=recording)
    if not other:
        return
    left_marks = stage(folder/'left-marked', paired.run, left['transport'], other, marks, right_marks=marks)
    saved = read(read(read(left_marks)['count_fit'])['measurement'])
    W.require(saved['transport'] == left['transport'] and saved['co_native'] == other,
              'Keep the paired Co transport and currents.')
    opposite = stage(folder/'left-stream', mirrored.run, schedule, other, recording,
                     schedule=schedule, right=recording, native=dict(co=other, ba=ba))
    if cal:
        left_fit = stage(folder/'left-range', continuous.run, cal, opposite,
                         calibration=cal, recording=opposite)
        result = stage(folder/'comparison', comparison.run, left_marks, left_fit, fit, declaration=left['pair'])
        data = read(result)
        for side, m, f in (('left', left_marks, left_fit), ('right', marks, fit)):
            W.require(data[side]['marked_fit'] == m and data[side]['continuous_fit'] == f,
                      'Use the original saved pair.')
        print('Completed', result['ref'])
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--schedule', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    run(bind(args.schedule), args.output.resolve())
