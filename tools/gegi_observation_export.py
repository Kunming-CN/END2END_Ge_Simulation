"""Export isolated first triggers or continuous accepted cards without source labels."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_observation_control as control

W = control.W

# Digest of the template, segments, angular settings and center response in
# the original three-view prediction. The calibration supplies the values.
POSITION_MODEL = 'aafddf9bc778d7813acf56afde3b1996242ae80863e17cb1cf20c7848026438f'


def export_positions(path,calibration):
    """Convert saved position fits with their own clock and the standalone activity model."""
    import gegi_spatial_mixed_response as mixed
    model = W.read(calibration)
    W.require(model['kind']==control.PORTABLE_KIND and model.pop('content_sha256')==W.digest(model),
              'Use the separate three-view activity calibration.')
    template,segments = model['template'],model['segments']
    positions = W.read(path)
    cfg = mixed.read(positions['declaration'])
    identity = dict(template=template,segments=segments,settings=positions['settings'],
                    center_sha256=cfg['center']['sha256'])
    W.require(W.digest(identity)==POSITION_MODEL,'Use the matching angular and center calibrations.')
    raw = mixed.read(cfg['samples'])
    W.require(raw['sample_period_ns']==template['sample_period_ns']
              and set(raw['views'])==set(positions['views'])==set(control.POSES)
              and all(v['phase_ns']==template['phase_ns'] for v in raw['views'].values()),
              'Match the three measured views, phase and sampling period.')
    data = mixed.spatial.measured_cards(mixed.fit_template(template),segments,positions,raw,
                                       include_intersections=True)
    return control.pattern_file(mixed.clean(data,template,segments=segments))


def export(path):
    import gegi_interior_measurement as isolated
    import gegi_position_region as region
    from gegi_midpoint import measured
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


def export_stream(path,calibration):
    import gegi_observed_stream_range as stream
    read = stream.read
    cal = W.read(calibration)
    recording = W.read(path)
    schedule = read(recording['schedule'])
    decl = read(schedule['declaration'])
    transport = read(decl['transport'])
    setup = read(transport['declaration'])
    poses = read(transport['co_schedule'])['cases']
    protocol = read(read(cal['clock'])['declaration'])
    template = stream.template(cal['prepared'])
    W.require(cal['kind']==stream.CALIBRATION and recording['kind']=='gegi_interior_stream_v1'
              and ('calibration' not in decl or decl['calibration']==stream.bind(calibration))
              and setup['response']==cal['response'] and recording['live_time_ns']==cal['live_ns']==template['live_time_ns']
              and schedule['exposure_ns']==cal['exposure_ns']==template['exposure_ns']
              and decl['protocol']==read(protocol['co_recordings'])['declaration']
              and setup['cobalt']==read(read(decl['protocol'])['schedule'])['declaration']
              and len(poses)==len(recording['recordings'])==3 and {p['pose'] for p in poses}=={0,1,2}
              and {p['id'] for p in poses}==set(recording['recordings']),
              'Use the matching three-view geometry, exposure and continuous acquisition.')
    views = {}
    for pose in poses:
        j,key = pose['pose'],pose['id']
        info = recording['recordings'][key]
        part = read(info['record'])
        r = part['recording']
        missing = [m['onset_ns'] for m in r['missing']]
        W.require(key==setup['views'][j]['id']==part['view'] and key not in cal['poses'][j]['background']['donors']
                  and part['native']==recording['native'] and part['schedule']==recording['schedule']
                  and r['status']==r['readout']['status'] and r['missing']==info['missing']
                  and r['committed']==info['committed']==len(r['cards'])==r['readout']['accepted_trigger_count']
                  and r['count']==info['count']==(None if missing else r['committed'])
                  and (not missing or (not r['checkpoint']['finalized']
                                       and r['checkpoint']['input_watermark_ns']==min(missing))),
                  'Keep each original clock, every accepted card and all open inputs.')
        views[control.POSES[j]] = dict(status=r['status'],cards=r['cards'],missing=missing)
    return stream.clean(dict(template,views=views),template)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--measurement',type=Path)
    source.add_argument('--recording',type=Path)
    source.add_argument('--positions',type=Path)
    parser.add_argument('--calibration',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if not args.positions and bool(args.recording)!=bool(args.calibration):
        parser.error('Supply --calibration with --recording or optionally with --positions.')
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep the observation in .local.')
    if args.positions:
        value = export_positions(args.positions,args.calibration or W.ROOT/control.PORTABLE)
    else:
        value = export_stream(args.recording,args.calibration) if args.recording else export(args.measurement)
    control.preserve(args.output,value)
