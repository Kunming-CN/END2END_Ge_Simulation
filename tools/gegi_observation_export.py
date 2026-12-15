"""Export isolated first triggers or continuous accepted cards without source labels."""
from __future__ import annotations

import argparse
from pathlib import Path

import gegi_observation_control as control

W = control.W

# Digest of the template, segments, angular settings and center response in
# the original three-view prediction. The calibration supplies the values.
POSITION_MODEL = 'aafddf9bc778d7813acf56afde3b1996242ae80863e17cb1cf20c7848026438f'


def position_model(calibration,settings,center):
    model = W.read(calibration)
    W.require(model['kind']==control.PORTABLE_KIND and model.pop('content_sha256')==W.digest(model),
              'Use the separate three-view activity calibration.')
    template,segments = model['template'],model['segments']
    identity = dict(template=template,segments=segments,settings=settings,center_sha256=center['sha256'])
    W.require(W.digest(identity)==POSITION_MODEL,'Use the matching angular and center calibrations.')
    return template,segments


def check_clock(raw,template):
    import gegi_spatial_samples as samples
    samples.check_geometry(raw,template)
    W.require(raw['sample_period_ns']==template['sample_period_ns']
              and raw['exposure_ns']==template['exposure_ns'] and raw['live_time_ns']==template['live_time_ns']
              and set(raw['views'])==set(control.POSES)
              and all(v['phase_ns']==template['phase_ns'] for v in raw['views'].values()),
              'Match the three measured views, exposure, phase and sampling period.')


def position_file(samples,calibration,center):
    """Use the existing position solver once for this anonymous recording."""
    import json
    import numpy as np
    import gegi_spatial_stream_positions as solver
    samples = samples.resolve()
    W.require(samples.is_relative_to(W.ROOT/'.local'),'Keep the anonymous recording under .local.')
    source = solver.bind(samples)
    folder = samples.parent/('positions' if samples.name=='samples.json' else samples.stem+'-positions')
    target = folder/'COMPLETE.json'
    if target.exists():
        prior = solver.read(W.read(target)['declaration'])
        W.require(prior['samples']==source and (not center or solver.bind(center)==prior['center']),
                  'The saved positions belong to a different recording or center response.')
        return target
    center = center or W.ROOT/'.local/gegi-corrected-center-calibration.npz'
    response = solver.bind(center)
    incident = solver.sites.incidence
    lines = list(incident.plane.LINE_ENERGIES_KEV[1:])
    template,_ = position_model(calibration,incident.hypotheses.configuration(lines),response)
    check_clock(solver.read(source),template)
    with np.load(center,allow_pickle=False) as archive:
        manifest = json.loads(archive['manifest_utf8'].tobytes())
    declaration = folder/'declaration.json'
    control.preserve(declaration,dict(kind=solver.KIND+'_declaration',samples=source,center=response,
        lines_keV=lines,native_channels=manifest['channels'],native_response_identity=manifest['native_response_identity'],
        software=[solver.bind(Path(m.__file__)) for m in (solver,solver.sites,solver.samples,solver.joint)],
        scope='Conditional positions on the three measured clocks. All trigger outcomes are retained.'))
    solver.save(target,solver.build(solver.bind(declaration)))
    return target


def export_positions(path,calibration):
    """Convert saved position fits with their own clock and the standalone activity model."""
    import gegi_spatial_mixed_response as mixed
    positions = W.read(path)
    cfg = mixed.read(positions['declaration'])
    template,segments = position_model(calibration,positions['settings'],cfg['center'])
    raw = mixed.read(cfg['samples'])
    check_clock(raw,template)
    W.require(set(positions['views'])==set(control.POSES),'Keep the three measured position results.')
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
    source.add_argument('--samples',type=Path)
    parser.add_argument('--center',type=Path)
    parser.add_argument('--calibration',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.center and not args.samples:
        parser.error('Supply --center only with --samples.')
    if not (args.samples or args.positions) and bool(args.recording)!=bool(args.calibration):
        parser.error('Supply --calibration with --recording or optionally with --positions or --samples.')
    W.require(args.output.resolve().is_relative_to(W.ROOT/'.local'),'Keep the observation in .local.')
    if args.positions or args.samples:
        calibration = args.calibration or W.ROOT/control.PORTABLE
        if args.samples:
            with W.execution_lease():
                args.positions = position_file(args.samples,calibration,args.center)
        value = export_positions(args.positions,calibration)
    else:
        value = export_stream(args.recording,args.calibration) if args.recording else export(args.measurement)
    control.preserve(args.output,value)
