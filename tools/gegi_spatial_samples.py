"""Anonymous measured samples for a continuous three-pose readout, one code per electrode and clock tick."""
from __future__ import annotations

import argparse
from base64 import b64decode,b64encode
from math import isfinite
from pathlib import Path
import zlib

import numpy as np

import gegi_spatial_recording as recording
from gegi_spatial_inputs import W, bind, joint, read, save, selection

KIND = 'gegi_spatial_samples_v1'
POSES = ('a','b_minus','b_plus')
digital = joint.digital


def geometry(data):
    """Read only the detector settings, in A, B-minus, B-plus order."""
    poses,angles = data.get('poses_mm'),data.get('rotation_y_deg')
    W.require(isinstance(poses,list) and isinstance(angles,list) and len(poses)==len(angles)==len(POSES)
              and all(isinstance(p,list) and len(p)==3 for p in poses)
              and all(type(x) in (int,float) and isfinite(x) for row in [*poses,angles] for x in row),
              'Supply three detector translations in mm and three Y rotations in degrees together.')
    return dict(poses_mm=poses,rotation_y_deg=angles)


def check_geometry(raw,template):
    # Older recordings identify only the three views and assume the calibrated setup.
    if 'poses_mm' in raw or 'rotation_y_deg' in raw:
        W.require(geometry(raw)==geometry(template),'Detector poses differ from the three-view calibration.')


def measurement(views,exposure,live,setup):
    """Use the detector configuration bound to the transport declaration."""
    return dict(kind=KIND,views=views,exposure_ns=exposure,live_time_ns=live,
                contact_ids=list(digital.CONTACT_IDS),sample_period_ns=digital._DT,volts_per_code=digital._LSB_V,
                digital_profile_sha256=digital.PROFILE_SHA256,digital_timing_sha256=digital.TIMING_SHA256,
                **geometry(read(setup['calibration'])))


def append_window(frames,first,codes):
    for i,frame in enumerate(codes.T,first):
        if i in frames:
            W.require(np.array_equal(frames[i],frame),'Two measured windows disagree on a shared ADC frame.')
        else:
            frames[i] = frame


def pack(rec):
    """Keep both prefix and complete views. No emission identity or simulation noise seed is exported."""
    recording.verify(rec)
    snapshot = rec['spatial']
    frames,events = {},[]
    header = snapshot['rows'][0]['context'] if snapshot['rows'] else None
    phase = header['adc_phase_ns'] if header else 0.
    n = rec['readout']['sample_frames_processed']
    for item in snapshot['rows']:
        ctx = item['context']
        a,b = item['window_span']
        W.require(ctx['adc_phase_ns']==phase and ctx['sample_period_ns']==digital._DT
                  and (a+joint.TRIGGER_INDEX)*digital._DT+phase==item['trigger_time_ns']
                  and b-a==len(joint.SAMPLE_NS),'Keep the original sampling origin for each trigger.')
        measured = dict(item['measured'])
        if item['window_status']=='captured':
            raw = zlib.decompress(b64decode(measured.pop('adc_i16_zlib')))
            W.require(0<=a<b<=n and selection._digest(raw)==measured['window_sha256'],
                      'Keep every measured code inside the committed clock.')
            append_window(frames,a,np.frombuffer(raw,dtype='<i2').reshape(len(digital.CONTACT_IDS),b-a))
        events.append(dict(id=item['id'],trigger_time_ns=item['trigger_time_ns'],rejection=item['rejection'],
                           flags=item['flags'],window_status=item['window_status'],window_span=[a,b],
                           context_span=[ctx['first_sample_index'],ctx['stop_sample_index']],
                           activity_groups=ctx['activity_groups'],pivot=ctx['pivot_activity_index'],measured=measured))
    indices = sorted(frames)
    data = np.asarray([frames[i] for i in indices],dtype='<i2').tobytes()
    return dict(status=rec['status'],committed=rec['committed'],count=rec['count'],phase_ns=phase,
                input_watermark_ns=snapshot.get('input_watermark_ns'),frames_processed=n,
                baseline_v=header['acquisition_baseline_v'] if header else None,flags=rec['readout']['flags'],
                overlap=snapshot['overlap'],events=events,indices=indices,
                frames_i16_zlib=b64encode(zlib.compress(data)).decode('ascii'),frames_sha256=selection._digest(data))


def unpack(view):
    """Return sorted absolute sample times in ns and an electrode-by-time matrix of signed codes."""
    idx = np.asarray(view['indices'],dtype=np.int64)
    raw = zlib.decompress(b64decode(view['frames_i16_zlib']))
    W.require(selection._digest(raw)==view['frames_sha256'] and np.all(np.diff(idx)>0)
              and np.all((idx>=0)&(idx<view['frames_processed'])),'Use the original ordered unique frames.')
    codes = np.frombuffer(raw,dtype='<i2').reshape(len(idx),len(digital.CONTACT_IDS)).T
    for event in view['events']:
        if event['window_status']=='captured':
            lo,hi = event['window_span']
            a,b = np.searchsorted(idx,[lo,hi])
            W.require(np.array_equal(idx[a:b],np.arange(lo,hi)) and
                      selection._digest(codes[:,a:b].tobytes())==event['measured']['window_sha256'],
                      'Reproduce each measured 34-contact window from the common time axis.')
    return idx*digital._DT+view['phase_ns'],codes


def export(source):
    result = read(source)
    table = read(result['schedule'])
    cfg = read(table['declaration'])
    transport = read(cfg['transport'])
    schedule = read(transport['co_schedule'])
    setup = read(transport['declaration'])
    by_pose = {r['pose']:r['id'] for r in schedule['exposures']}
    W.require(result['producer']==bind(Path(recording.__file__)) and result['observer']==bind(Path(recording.spatial.__file__))
              and schedule['declaration']==transport['declaration'] and len(schedule['exposures'])==3
              and set(by_pose)=={0,1,2} and set(by_pose.values())==set(result['recordings'])
              and [by_pose[i] for i in range(3)]==[v['id'] for v in setup['views']],
              'Keep the original three measured views in physical pose order.')
    views = {}
    for j,name in enumerate(POSES):
        key = by_pose[j]
        report = result['recordings'][key]
        item = read(report['record'])
        rec = item['recording']
        W.require(item['view']==key and all(item[k]==result[k] for k in ('schedule','native','observer','producer'))
                  and all(rec[k]==report[k] for k in ('status','missing','committed','count')),
                  'Bind every view to the same recording and available prefix.')
        views[name] = pack(rec)
        unpack(views[name])
    return measurement(views,table['exposure_ns'],result['live_time_ns'],setup)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recording',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    path = args.output.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not path.exists(),'Keep observations private and distinct.')
    value = export(bind(args.recording))
    save(path,value)
    for name,view in value['views'].items():
        print(name,view['status'],len(view['events']),len(view['indices']))
