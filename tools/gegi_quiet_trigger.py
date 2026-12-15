"""Joint fixed-anchor retention bounds from a finite clock and known pulse additions."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_adc_measurement_kernel as adc
import gegi_exposure_stream as stream
import gegi_pulse_stream as pulse
import gegi_quiet_clock as clock

W,read,bind=clock.W,clock.read,clock.bind
D=clock.digital
KIND='gegi_quiet_trigger_v1'
GAP=pulse._QUIET_SAMPLES
GAIN=pulse._SLOW_GAIN
FACES=tuple(np.arange(34)[s] for s in pulse._FACES)


def _failure(margin,sd,noise,rounding):
    """One-sided union of a Cantelli tail and a Gaussian tail, in keV.

    Outside rail events, rounding costs at most half a code per sample.
    Split the remaining margin before observing any random voltage.
    The slow and fast tails need no normal approximation.
    """
    available=margin-rounding-1.e-6
    if available<=0.:
        return 1.
    allowance=available*(sd/(noise+sd))**(2./3.)
    prior=sd**2/(sd**2+allowance**2) if sd else 0.
    gaussian=.5*math.erfc((available-allowance)/(math.sqrt(2.)*noise))
    return min(1.,prior+gaussian)


def _rail(signal,mu,cov):
    # One envelope per contact for BOTH exponential tails over the whole
    # window, then a union over contacts and Gaussian sample excursions.
    rms=np.sqrt(cov.diagonal().reshape(mu.shape)+mu**2).sum(axis=1)
    rail=(min(-D._ADC_MIN,D._ADC_MAX)-.5)*D._LSB_V
    free=rail-np.max(np.abs(signal),axis=1)-8.*adc.SIGMA_V
    if np.min(free)<=0.:
        return 1.
    return min(1.,float(np.sum((rms/free)**2))+signal.size*math.erfc(8./math.sqrt(2.)))


def _window(event,signal,mu,cov):
    """Sufficient single-group support with every ambiguous end retained."""
    n=signal.shape[1]
    start=event['anchor_index']-event['first_sample_index']
    first=start+1
    decay=np.exp(-np.arange(n)[:,None]*stream.SAMPLE_PERIOD_NS/clock.TAUS)
    center=signal+mu@decay.T-np.asarray(event['selector_covariates']['acquisition_baseline_v'])[:,None]
    eye=np.eye(n)
    a=stream._ALPHA
    # Row j is the change in the corrected two-sample moving average.
    change=np.zeros_like(eye)
    change[2:]=(eye[2:]+(1.-a)*eye[1:-1]-a*eye[:-2])/(2.*GAIN)
    face=np.array([center[ix].sum(axis=0) for ix in FACES])@change.T
    end=start
    while end+1<n and min(face[:,end+1])>=pulse._TRIGGER_KEV:
        end+=1
    last=end+GAP
    slow_lo,slow_hi=[start+v//stream.SAMPLE_PERIOD_NS for v in pulse._SLOW_NS]
    W.require(first<=end and start>GAP and slow_lo-pulse._SLOW_LOOKBACK-1>=0
              and start-GAP-pulse._FAST_SAMPLES-2>=0 and max(slow_hi,last+2*GAP)<n
              and event['stop_sample_index']<=event['selector_covariates']['acquisition_live_samples'],
              'The sufficient rising block must fit the original closed finite support.')
    costs={'rail':[_rail(signal,mu,cov)],'quiet':[],'rise':[],'charge':[],'strips':[]}

    def require_above(key,ix,w,threshold):
        # The same contact sum is used at every sample. Apply its exact
        # two-coefficient functional to the conditional covariance.
        c=np.tile(w@decay,len(ix))
        k=(2*ix[:,None]+np.arange(2)).ravel()
        variance=float(c@cov[np.ix_(k,k)]@c)
        sd=math.sqrt(variance)
        noise=adc.SIGMA_V*math.sqrt(len(ix)*float(w@w))
        rounding=.5*D._LSB_V*len(ix)*np.abs(w).sum()
        margin=float(center[ix].sum(axis=0)@w)-threshold
        costs[key].append(_failure(margin,sd,noise,rounding))

    # Consecutive coincident changes fix the first activity at start+1.
    # Anything in the next GAP samples necessarily joins the same group.
    for j in range(2,n):
        for ix in FACES:
            if first<=j<=end:
                require_above('rise',ix,change[j],pulse._TRIGGER_KEV)
            elif j<first or j>last:
                for sign in (-1.,1.):
                    require_above('quiet',ix,sign*change[j],-pulse._QUIET_KEV)
    witnesses=[]
    for stop in range(end,last+1):
        # Telescope the change rows into the actual settled minus initial
        # block means used by _local_activity. No intervening group exists.
        settled=stop+2*GAP
        w=sum(change[first-j:settled+1-j].sum(axis=0) for j in range(GAP))/GAP
        steps=center@w
        pairs=[]
        for ix in FACES:
            require_above('charge',ix,w,pulse.MIN_COLLECTED_KEV)
            strips=[i for i in ix if i+1 not in pulse._GUARDS]
            pairs.append(sorted(strips,key=lambda i:steps[i],reverse=True)[:2])
        pair=max(pairs,key=lambda p:steps[p[1]])
        for i in pair:
            require_above('strips',np.array([i]),w,pulse.MIN_COLLECTED_KEV)
        witnesses.append(dict(last_change=stop,contact_ids=[int(i+1) for i in pair],
                              smaller_step_keV=float(steps[pair[1]])))
    return dict(original_trigger_id=event['original_trigger_id'],anchor_index=event['anchor_index'],
                required_coincident_changes=[first,end],allowed_last_change=[end,last],
                witnesses=witnesses,failure_upper={key:math.fsum(values) for key,values in costs.items()})


def _bounds(group,signal,obs,bank):
    receipt=read(bank['result'])
    W.require(receipt['summary']==bank['summary'] and receipt['moments']==bank['moments'],
              'Use the saved conditional moments and matching quiet mass.')
    with np.load(clock.signals._path(bank['moments']),allow_pickle=False) as pack:
        mean,cov=pack['mean_V'],pack['covariance_V2']
    windows=[]
    for i,event in enumerate(obs['events']):
        block=slice(i*68,(i+1)*68)
        windows.append(_window(event,signal[:,event['union_columns']],mean[i],cov[block,block]))
    # Boole's inequality requires no independence across windows, cuts,
    # contexts or proposed group ends. Outside guaranteed quiet use [0,1].
    failure=math.fsum(v for e in windows for v in e['failure_upper'].values())
    quiet=bank['summary']['quiet_probability_bounds'][0]
    lower=quiet*max(0.,1.-failure)
    return dict(source=bank['source'],signal_sha256=group['signal_sha256'],windows=windows,
                guaranteed_quiet_mass=quiet,quiet_failure_union=failure,
                joint_retention_bounds=[lower,1.],max_log_selection_adjustment=-math.log(lower) if lower else None)


def run(declaration,folder):
    cfg=read(declaration)
    quiet=read(cfg['clock'])
    injected=read(cfg['adc'])
    union=read(cfg['union'])
    plan=read(injected['declaration'])
    obs=read(quiet['observation'])
    donor=read(plan['donor'])
    admission=read(donor['plan'])['observed_cell_admission']
    for name,digest in admission['source_sha256'].items():
        W.require(W.sha(W.ROOT/name)==digest,'Keep the admitted finite selector.')
    ids=cfg['selected_original_trigger_ids']
    W.require(cfg['kind']==KIND+'_declaration' and quiet['kind']==clock.KIND
              and read(quiet['declaration'])['adc']==cfg['adc'] and plan['union']==cfg['union']
              and ids==quiet['selected_original_trigger_ids']==injected['selected_original_trigger_ids']
              and quiet['taus_ns']==clock.TAUS.tolist() and pulse._FAST_SAMPLES==2
              and pulse.trigger_threshold('standard')==pulse._TRIGGER_KEV>pulse._QUIET_KEV
              and obs['shared_clock_and_adc_operator']['sample_period_ns']==stream.SAMPLE_PERIOD_NS
              and not (folder/'COMPLETE.json').exists(),'Use the bound two-pole clock and original readout.')
    with np.load(clock.signals._path(union['basis']),allow_pickle=False) as pack:
        columns=pack['volts_per_keV']
    groups=[]
    for group in injected['groups']:
        signal=columns[:,:,group['columns']]@group['energies_keV']
        W.require(clock.signals.files._array_sha(signal)==group['signal_sha256'],'Retain the exact test addition.')
        alternatives=[_bounds(group,signal,obs,p) for p in quiet['positions']]
        groups.append(dict(order_indices=group['order_indices'],point_indices=group['point_indices'],
                           signal_sha256=group['signal_sha256'],alternatives=alternatives))
    folder.mkdir(parents=True,exist_ok=True)
    clock.signals.cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,
        archive=quiet['archive'],observation=quiet['observation'],selected_original_trigger_ids=ids,
        groups=groups,scope=cfg['scope'],status='fixed_injection_selection_bounds_only',
        sigma_V=adc.SIGMA_V,lsb_V=D._LSB_V,producer=bind(Path(__file__)),new_noise=0,new_native=0,
        new_transport=0,new_selector_evaluations=0,new_population_draws=0,
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    for g in groups:
        print(g['order_indices'],[a['joint_retention_bounds'] for a in g['alternatives']])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the declared calculation under .local.')
    run(bind(args.declaration),target)
