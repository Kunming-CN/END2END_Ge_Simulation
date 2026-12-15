"""Two-pole forward response on the union of observed mixed trigger windows."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import math
from pathlib import Path

import numpy as np

import gegi_adc_measurement_kernel as kernel
import gegi_exposure_stream as exposure
import gegi_spatial_samples as samples
from gegi_spatial_recording import mixed, model, stream
from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_window_response_v1'


def _predict(view,components,live_ns):
    """For a hypothesized history, score each measured code once at its original sample time."""
    times,codes = samples.unpack(view)
    phase = view['phase_ns']
    stop = view['input_watermark_ns'] if view['status']=='open' else live_ns
    W.require(0<=stop<=live_ns and view['frames_processed']==max(0,math.ceil((stop-phase)/exposure.SAMPLE_PERIOD_NS))
              and all(t<stop for _,t,_ in components),'Predict only samples before the known input boundary.')
    if not len(times):
        return times,None,dict(status='no_captured_samples',codes=0)
    clock = exposure.ADCExposure(components,live_time_ns=live_ns,phase_ns=phase)
    # The clock gathers terminal pole contributions even if no retained time lies inside a pulse.
    means = clock._analog(times)
    logp = kernel.adc_log_probabilities(codes,means)
    residual = codes*samples.digital._LSB_V-means
    rail = (codes==samples.digital._ADC_MIN)|(codes==samples.digital._ADC_MAX)
    per_contact = logp.sum(axis=1).tolist()
    return times,means,dict(status='fixed_samples',codes=int(codes.size),rails=int(rail.sum()),
                log_mass=math.fsum(per_contact),per_contact_log_mass=per_contact,
                rms_V=float(np.sqrt(np.mean(residual**2))),
                analog_sha256=kernel.storage.sha(np.asarray(means,dtype='<f8',order='C').tobytes()))


def response(view,components,live_ns):
    return _predict(view,components,live_ns)[2]


def check_history(view,components,live_ns):
    """Compare the clock with a direct sum of each signed pulse, including all earlier decays."""
    times,mean,score = _predict(view,components,live_ns)
    if not score['codes']:
        return score
    direct = np.zeros(mean.shape)
    # Only pulses already past their last native knot at the first sample of each
    # connected span contribute to this diagnostic. Keep both signed pole states.
    starts = np.maximum.accumulate(np.where(np.r_[True,np.diff(view['indices'])>1],times,-np.inf))
    previous = np.zeros(mean.shape)
    for native,onset,scale in components:
        lo = int(times.searchsorted(onset))
        if lo==len(times):
            continue
        signal = scale*model.pulse._sample_pulse(native,times[lo:]-onset)
        direct[:,lo:] += signal
        carried = starts[lo:]>=onset+native.time_ns[-1]
        previous[:,lo:] += signal*carried
    difference = float(np.max(np.abs(mean-direct)))
    W.require(np.allclose(mean,direct,rtol=1.e-10,atol=1.e-12),
              'Both independent expressions for the signed electrode response must agree.')
    return dict(score,maximum_discrepancy_V=difference,
                carried_peak_V=float(np.max(np.abs(previous))),
                carried_rms_V=float(np.sqrt(np.mean(previous**2))),
                carried_above_one_code=int(np.sum(np.abs(previous)>samples.digital._LSB_V)))


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    result = read(cfg['recording'])
    raw = read(cfg['samples'])
    schedule = read(result['schedule'])
    params,clocks,plans,duration,tail = stream.inputs(schedule['declaration'])
    W.require(cfg['kind']==KIND+'_declaration' and raw==samples.export(cfg['recording'])
              and raw['live_time_ns']==duration+tail and all(type(s) is int for s in params['noise_seeds'].values()),
              'Use the matching noisy continuous readout and original unique samples.')
    labels = {row['pose']:row['id'] for row in read(read(params['transport'])['co_schedule'])['exposures']}
    report = {}
    with ExitStack() as stack:
        store = mixed.Currents()
        views = {key:[] for key in clocks['co']}
        for k,plan in plans.items():
            done = read(result['native'][k])
            W.require(done['plan']==params['plans'][k] and done['native_response_identity']==plan['native_response_identity'],
                      'Keep both stores on the original detector.')
            for name,rows in store.attach(stack,k,done,plan,clocks[k]).items():
                key = name if k=='co' else clocks[k][name]['view']
                views[key].extend(rows)
        for j,name in enumerate(samples.POSES):
            key = labels[j]
            obs = raw['views'][name]
            stop = obs['input_watermark_ns'] if obs['status']=='open' else raw['live_time_ns']
            rows = sorted(views[key],key=lambda item:item[0])
            W.require([[t,*r['source_parent_identity']] for t,r in rows]==schedule['order'][key],
                      'Use the recorded source clock including all late and unresolved groups.')
            components = []
            for onset,row in rows:
                if onset>=stop:
                    break
                event,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
                W.require(row['native_qualified'] and row['source_parent_identity']==event['input_group']['source_parent_identity']
                          and event['input_event_sha256']==row['input_sha256'] and model.pulse.D.terminal_contacts_complete(event),
                          'Never assign a missing current to a silent outcome.')
                components.append((model.pulse.prepare_native(signals,plans['co']['native_channels'],terminal_complete=True),onset,1.))
            W.require(len(components)==read(result['recordings'][key]['record'])['recording']['groups_used'],
                      'Keep non-triggering groups before the watermark.')
            score = check_history(obs,components,raw['live_time_ns'])
            report[name] = dict(score,groups=len(components),clock=obs['status'],stop_ns=stop)
    return dict(kind=KIND,producer=bind(Path(__file__)),declaration=declaration,
                sigma_V=kernel.SIGMA_V,volts_per_code=raw['volts_per_code'],views=report,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the measured forward check private.')
    out = build(bind(path))
    save(target,out)
    for name,r in out['views'].items():
        print(name,r['codes'],r.get('maximum_discrepancy_V'),r.get('carried_rms_V'))
