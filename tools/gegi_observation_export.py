"""Combine isolated first triggers for Control, keeping transport labels separate."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_interior_measurement as isolated
import gegi_observation_control as control
import gegi_position_region as region
from gegi_midpoint import measured

W = isolated.W


def export(path):
    data = W.read(path)
    W.require(data['kind']==isolated.KIND+'_measurement' and
              data['producer']==isolated.bind(Path(isolated.__file__)) and
              data['fields']==[*region.LABELS,'unknown'] and len(data['views'])==3,
              'Use a completed isolated three-pose measurement with the original marks.')
    components = []
    for isotope in ('co','ba'):
        rows,_ = measured(data[isotope+'_native'],data['columns'][isotope],path.parent,
                          isotope,data['views'])
        components.append(rows)
    views = {}
    for pose,co,ba in zip(control.POSES,*components,strict=True):
        # Canonical order depends on measured fields alone, never on component or parent ID.
        triggers = sorted(co['triggers']+ba['triggers'],key=W.encoded)
        views[pose] = dict(triggers=triggers,unknown=co['unknown']+ba['unknown'])
    raw = control.measurement(dict(kind=region.estimator.measured.KIND+'_observation',
                                   seconds=data['seconds'],views=views))
    source = isolated.read(data['transport'])
    calibration = isolated.read(isolated.read(source['declaration'])['calibration'])
    marks = region.estimator.measured.observation(raw)
    for row,expected in zip(marks,data['counts'],strict=True):
        tally = region.counts(row['marks'],row['unknown'],calibration['window_keV'])
        W.require([tally['marks'][x] for x in region.LABELS]+[tally['unknown']]==expected,
                  'The combined triggers and unresolved counts must reproduce each saved view.')
    return raw


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measurement',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep the observation in .local.')
    control.preserve(args.output,export(args.measurement))
