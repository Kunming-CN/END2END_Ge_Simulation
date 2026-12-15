"""Finite-start Poisson current overlap and quiet-window electronic tails.

Mark a parent by its complete history. Pull all window spans back to
parent birth time, then take the union within the mark. For the subset
with no current and no potentially contributing failed group, each window
contains exactly two free pole decays per contact. Integrate their joint
first and second cumulants with the same parent clock across windows.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np

import gegi_clustered_history as signals
import gegi_guided_cobalt_positions as guided
import gegi_parent_population as population

W=signals.W
read=signals.read
bind=signals.bind
digital=signals.digital
KIND='gegi_quiet_clock_v1'
TAUS=np.array([digital._TAU,digital._BANDWIDTH_TAU],float)
GAIN=TAUS[0]/(TAUS[0]-TAUS[1])


def merge(intervals,clock):
    result=[]
    for start,stop in sorted(intervals):
        a,b=max(start,clock[0]),min(stop,clock[1])
        if a>=b:
            continue
        if result and a<=result[-1][1]:
            result[-1][1]=max(result[-1][1],b)
        else:
            result.append([a,b])
    return result


def complement(intervals,clock):
    left=clock[0]
    for a,b in intervals:
        if left<a:
            yield left,a
        left=b
    if left<clock[1]:
        yield left,clock[1]


def duration(intervals):
    return math.fsum(b-a for a,b in intervals)


def current_support(pulse):
    """Finite intervals driven on any contact. Endpoint choices have zero time mass."""
    active=np.any(pulse.drive_V[:,:,:-1]!=0.,axis=(0,1))
    edge=np.flatnonzero(np.diff(np.r_[False,active,False]))
    return pulse.time_ns[edge].reshape(-1,2).tolist()


def _poles(pulse,age):
    if age<=0.:
        return np.zeros((34,2))
    k=np.searchsorted(pulse.time_ns,age,side='right')-1
    dt=(age-pulse.time_ns[k])/TAUS[:,None]
    state=pulse.knot_V[:,:,k]*np.exp(-dt)-pulse.drive_V[:,:,k]*np.expm1(-dt)
    return state.T*np.array([GAIN,-GAIN])


def _mark(pid,mass,groups,clock,windows):
    hits=[]
    missing=[]
    latest_birth=clock[0]
    for delay,pulse in groups:
        W.require(math.isfinite(delay) and delay>=0.,'Keep the actual daughter and group delays.')
        if clock[0]+delay>windows[-1][1]:
            continue
        if pulse is None:
            # The incomplete drift cannot exclude any earlier onset.
            missing.append((clock[0],windows[-1][1]-delay))
            latest_birth=max(latest_birth,windows[-1][1]-delay)
            continue
        for a,b in current_support(pulse):
            latest_birth=max(latest_birth,windows[-1][1]-delay-a)
            for start,stop in windows:
                hits.append((start-delay-b,stop-delay-a))
    known=merge(hits,clock)
    possible=merge(hits+missing,clock)
    quiet=list(complement(possible,clock))
    return dict(parent_id=pid,prior_mass=mass,group_delays_ns=[d for d,_ in groups],
                known_overlap_ns=known,possible_overlap_ns=possible,quiet_ns=quiet,
                possible_start_exposure_ns=min(clock[1],latest_birth)-clock[0],
                failed_group_count=len(missing))


def _law(source,reader,bank,last):
    spec=source['specification']
    if bank is not None:
        # Weighted guided positives carry p/q divided by the original
        # parent count. Their complement is one zero atom.
        for pid,atom in bank.atoms.items():
            yield pid,atom['mass'],atom['groups']
        return
    for p in source['measure']['parents']:
        if p['deposition_status']=='zero_deposit':
            continue
        W.require(p['association_status']=='complete_transport_parent_association',
                  'Use the full parent partition, including late groups.')
        groups=[]
        for g in p['native_groups']:
            delay=g['onset_from_parent_ns']
            pulse=None
            if spec['parent_birth_interval_ns'][0]+delay<=last:
                try:
                    pulse,_=reader._group(g)
                except population.single.ParentResponseUnavailable:
                    pass
            groups.append((delay,pulse))
        yield p['parent_id'],p['prior_mass'],groups


def _family(source,reader,bank,windows):
    spec=source['specification']
    clock=spec['parent_birth_interval_ns']
    rate=population.source_rate_per_second(spec)*1.e-9
    n=len(windows)
    rows=[]
    mean=np.zeros((n,34,2))
    covariance=np.zeros((n*34,2,n*34,2))
    tau_pair=1./(1./TAUS[:,None]+1./TAUS[None,:])
    for pid,mass,groups in _law(source,reader,bank,windows[-1][1]):
        row=_mark(pid,mass,groups,clock,windows)
        rows.append(row)
        if not row['possible_start_exposure_ns']:
            continue
        for a,b in row['quiet_ns']:
            # As birth t moves left from b the first-sample states decay
            # by exp((t-b)/tau). A quiet interval crosses no drive knot
            # with nonzero current at a first sample. Sum groups BEFORE
            # taking outer products so cascade cross terms survive.
            poles=np.zeros_like(mean)
            for delay,pulse in groups:
                if pulse is not None:
                    for j,(start,_) in enumerate(windows):
                        poles[j]+=_poles(pulse,start-delay-b)
            if not poles.any():
                continue
            mean+=rate*mass*poles*(-TAUS*np.expm1(-(b-a)/TAUS))
            coeff=poles.reshape(-1,2)
            kernel=-tau_pair*np.expm1(-(b-a)/tau_pair)
            covariance+=rate*mass*np.einsum('ia,jb,ab->iajb',coeff,coeff,kernel)
    npositive=len(rows)
    zero=1.-math.fsum(r['prior_mass'] for r in rows)
    W.require(0.<=zero<=1. and (bank is None or zero==1.-bank.hit),
              'Retain the full zero mass and every positive mark without renormalization.')
    def intensity(key):
        return rate*math.fsum(r['prior_mass']*duration(r[key]) for r in rows)
    # No potentially started group by the last sample is a subset of quiet.
    mu_start=rate*math.fsum(r['prior_mass']*r['possible_start_exposure_ns'] for r in rows)
    summary=dict(id=spec['id'],activity_per_second=rate*1.e9,clock_ns=clock,parents=spec['initial_parent_count'],
        nonzero_parents=npositive,zero_parents=spec['initial_parent_count']-npositive,zero_mass=zero,
        known_overlap_intensity=intensity('known_overlap_ns'),possible_overlap_intensity=intensity('possible_overlap_ns'),
        possible_start_intensity=mu_start,failed_parent_ids=[r['parent_id'] for r in rows if r['failed_group_count']],
        marks=rows)
    return summary,mean,covariance.reshape(mean.size,mean.size)


def _summarize(families):
    def total(key):
        return math.fsum(r[key] for r in families)
    known=total('known_overlap_intensity')
    possible=total('possible_overlap_intensity')
    started=total('possible_start_intensity')
    W.require(0.<=known<=possible<=started,'The certain, possible and started parent sets must be nested.')
    return dict(known_overlap_intensity=known,possible_overlap_intensity=possible,
        possible_start_intensity=started,log_quiet_bounds=[-possible,-known],
        quiet_probability_bounds=[math.exp(-possible),math.exp(-known)],
        overlap_probability_bounds=[-math.expm1(-known),-math.expm1(-possible)],
        known_current_probability=-math.expm1(-known),
        unresolved_probability=math.exp(-known)*-math.expm1(-(possible-known)),
        quiet_after_prior_activity_probability=math.exp(-possible)*-math.expm1(-(started-possible)),
        no_possible_start_probability=math.exp(-started))


def run(declaration,folder):
    cfg=read(declaration)
    history=read(cfg['history'])
    adc=read(cfg['adc'])
    background=read(history['backgrounds'])
    spec=read(background['declaration'])
    empty=read(spec['reference'])
    obs=read(history['observation'])
    ids=cfg['selected_original_trigger_ids']
    W.require(cfg['kind']==KIND+'_declaration' and read(adc['declaration'])['history']==cfg['history']
              and ids==background['selected_original_trigger_ids']==obs['selected_original_trigger_ids']
              and read(empty['declaration'])['initial_daughter_count']==0
              and obs['electronic_initial_state']==dict(kind='quiet_zero_at_t0',t0_ns=0.)
              and not (folder/'COMPLETE.json').exists(),'Use the original empty start, full group and fixed signals.')
    op=obs['shared_clock_and_adc_operator']
    times=np.array(obs['union_sample_indices'],float)*op['sample_period_ns']+op['adc_phase_ns']
    windows=[(float(times[e['union_columns'][0]]),float(times[e['union_columns'][-1]])) for e in obs['events']]
    W.require(signals.files._array_sha(times)==obs['absolute_sample_times_ns_sha256']
              and times[-1]==background['last_sample_ns'] and windows==sorted(windows),
              'Use first through last original samples in chronological order.')
    projected=read(spec['response_selection']['projected_result'])
    native=read(projected['rows'][0]['response'])['identity']['new_parent_response']
    channels=native['channels']
    moving=spec['moving_family']
    folder.mkdir(parents=True,exist_ok=True)
    positions=[]
    common={}
    for entry,saved in zip(spec['positions'],background['alternatives'],strict=True):
        label=entry['id']
        W.require(label==saved['source']['id'] and entry['model']==saved['model'],'Retain each complete position law.')
        path=folder/(label+'.json')
        if not path.exists():
            families=[]
            with population.PopulationResponseReader(W.ROOT,entry['model'],native['native_response_identity'],channels) as reader:
                for sid,source in reader.sources.items():
                    bank=None
                    if sid==moving:
                        bank=guided.GuidedBank(spec['guided_native'],entry,source,moving,native,times[-1])
                        W.require(bank.support==saved['support'][sid],'Keep the same unknown and zero mark masses.')
                    key=(sid,label if bank else W.digest(source['specification']))
                    if key not in common:
                        common[key]=_family(source,reader.readers[sid],bank,windows)
                    families.append(common[key])
            marks,means,covs=zip(*families,strict=True)
            mean=sum(means)
            cov=sum(covs)
            summary=_summarize(marks)
            arrays=folder/(label+'-poles.npz')
            if not arrays.exists():
                signals.files.save_npz(arrays,dict(declaration=declaration,source=saved['source'],windows_ns=windows),
                                       mean_V=mean,covariance_V2=cov)
            signals.cells.fit.save(path,dict(declaration=declaration,source=saved['source'],families=marks,
                summary=summary,moments=bind(arrays),model=entry['model'],producer=bind(Path(__file__))))
        result=W.read(path)
        W.require(result['declaration']==declaration and result['source']==saved['source'],'Keep all earlier results.')
        positions.append(dict(source=result['source'],result=bind(path),summary=result['summary'],moments=result['moments']))
        print(label,result['summary'],flush=True)
    signals.cells.fit.save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,archive=obs['archive'],
        selected_original_trigger_ids=ids,observation=history['observation'],windows_ns=windows,taus_ns=TAUS.tolist(),
        layout='Window in original order, contact 1 through 34, then signed slow and fast pole voltages at first sample.',
        positions=positions,scope=cfg['scope'],status='finite_clock_conditional_only',producer=bind(Path(__file__)),
        new_noise=0,new_native=0,new_transport=0,new_selector_evaluations=0,new_population_draws=0,
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the declared calculation under .local.')
    run(bind(args.declaration),target)
