"""Continuous isotope fraction for a count-stopped single-view acquisition."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from numpy.polynomial import Polynomial

import gegi_strip_activity_profile as strips

W,read,bind,save=strips.W,strips.read,strips.bind,strips.save
KIND='gegi_count_stop_mixture_v1'


def delayed_marks(prompt,rows,live,tail):
    done=read(prompt['native'])
    plan=read(done['plan'])
    batch=read(plan['library'])
    W.require(batch['live_time_ns']==live,'Keep the original recording duration.')
    bank,_=strips.prompt._bank(done,plan,batch,plan['native_channels'])
    pulse=strips.model.pulse
    for r in rows:
        delay,current=bank[r['parent']][r['group_index']]
        W.require(delay==r['delay_ns'] and tail<=delay<live and current is not None,
                  'Only delayed currents with a complete native response require a new mark.')
        # No signal or noise precedes the isolated pulse. Retain the
        # original ADC phase without allocating milliseconds of zeros.
        lead=delay%pulse.D._DT
        times,codes=pulse.acquire([(current,lead,1.)],phase_ns=0.,noise_seed=None)
        events=pulse.reconstruct(times,codes,trigger_profile='standard')['events']
        W.require(len(events)<=1,'The isolated model permits only one card per parent.')
        ids=events[0]['step_contact_ids'] if events else []
        r.update(phase_delay_ns=lead,triggered=bool(events),contacts=ids,marked=bool(strips.marks(ids)[8]),
                 uniform_weight=(live-delay)/(live-tail),final_weight=0.)
    return rows


def probabilities(n,marked,triggered):
    W.require(0<marked<triggered<n,'The three observed classes require a supported empirical response.')
    return [marked/n,(triggered-marked)/n,(n-triggered)/n]


def fit(counts,cs,final_cs,co):
    """Sum over the class of the last birth before profiling the fraction.

    With ordinary cell probabilities p_i and final probabilities q_i,
    the likelihood is proportional to prod(p_i ** (x_i-1)) times
    S=sum_i x_i*q_i*prod_{j!=i} p_j. Both cell laws are affine in f.
    Clearing strictly positive denominators in d(log L)/df leaves
    a polynomial of degree at most five. Include both pure isotopes.
    """
    n=sum(counts)
    p=[Polynomial([a,b-a]) for a,b in zip(cs,co,strict=True)]
    q=[Polynomial([a,b-a]) for a,b in zip(final_cs,co,strict=True)]
    others=[p[1]*p[2],p[0]*p[2],p[0]*p[1]]
    s=sum(x*v*w for x,v,w in zip(counts,q,others,strict=True))
    score=s.deriv()*math.prod(p)+s*sum((x-1)*v.deriv()*w for x,v,w in zip(counts,p,others,strict=True))
    trials=[0.,1.]+sorted(float(z.real) for z in score.roots() if z.imag==0 and 0<z.real<1)
    def loglik(f):
        # Divide by the same iid empirical likelihood for all positions.
        main=sum(x*math.log(float(v(f))*n/x) for x,v in zip(counts,p,strict=True))
        correction=math.log(sum(x*float(w(f))/float(v(f)) for x,v,w in zip(counts,p,q,strict=True))/n)
        return main+correction
    values=[loglik(f) for f in trials]
    k=values.index(max(values))
    return dict(co_fraction=trials[k],log_likelihood=values[k],trial_fractions=trials,trial_log_likelihoods=values)


def alternatives(base,delayed,grid,counts,rate,missing):
    n=base['parents']
    inc=sum(r['uniform_weight'] for r in delayed if r['triggered'])
    chosen=sum(r['uniform_weight'] for r in delayed if r['marked'])
    for plus in range(missing+1):
        for hit in range(plus+1):
            marked=base['counts'][8]+hit
            total=base['counts'][0]+plus
            cs=probabilities(n,marked+chosen,total+inc)
            final=probabilities(n,marked,total)
            profiles={k:fit(counts,cs,final,p) for k,p in grid.items()}
            best=max(r['log_likelihood'] for r in profiles.values())
            for r in profiles.values():
                r.update(relative_likelihood=math.exp(r['log_likelihood']-best),
                         co_Bq=rate*r['co_fraction'],cs_Bq=rate*(1-r['co_fraction']))
            yield dict(additional_counts=[hit,plus-hit,missing-plus],uniform_cs=cs,final_cs=final,
                       profiles=profiles,maximizers=[k for k,p in profiles.items() if p['log_likelihood']==best])


def run(declaration,folder):
    cfg=read(declaration)
    for item in cfg['inputs']:
        strips.model.bound(item)
    src=read(cfg['strip'])
    prompt=read(cfg['prompt'])
    acq=read(cfg['acquisition'])
    original=read(cfg['activity'])
    base=read(src['declaration'])
    initial=read(read(base['mixed'])['declaration'])
    clock=original['clock']
    n=clock['parent_count']
    live=acq['live_time_ns']
    tail=acq['identity']['readout_tail_ns']
    observed=src['observed']
    k,h=observed['counts'][0],observed['counts'][8]
    counts=[h,k-h,n-k]
    W.require(cfg['kind']==KIND+'_declaration' and src['kind']==strips.KIND and base['prompt']==cfg['prompt']
              and read(prompt['declaration'])['activity']==cfg['activity'] and initial['acquisition']==cfg['acquisition']
              and acq['identity']['source_config']['stop']['mode']=='count' and n==observed['parents']
              and src['marks'][8]=='X1-8' and prompt['observed']['counts']==counts[:2] and min(counts)>0
              and (live-tail)*1e-9==clock['last_birth_s'] and base['noise_seed'] is None and base['phase_ns']==0.
              and not (folder/'COMPLETE.json').exists(),'Preserve the same count stop, complete cards and phase.')
    co=read(base['cobalt'])
    for completion in (co['native'],read(co['declaration'])['reference_native']):
        W.require(all(g['group']['group_origin_time_ns']<tail for g in read(read(completion)['plan'])['groups']),
                  'The cobalt bank must be eligible even at the final birth.')
    rows=read(src['cesium_readout'])['rows']
    missing=[r for r in rows if r['status']=='missing']
    late=[r for r in rows if r['status']=='birth_dependent']
    W.require(src['cesium']['unknown']==len(missing)+len(late) and all(r['delay_ns']<tail for r in missing)
              and not any(r['unknown'] for r in src['cobalt'].values()),'Preserve every unresolved response.')
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'delayed.json'
    producer=bind(Path(__file__))
    if not path.exists():
        save(path,dict(declaration=declaration,producer=producer,rows=delayed_marks(prompt,late,live,tail)))
    stage=W.read(path)
    W.require(stage['declaration']==declaration and stage['producer']==producer,'Resume the same delayed marks.')
    grid={key:probabilities(r['parents'],r['counts'][8],r['counts'][0]) for key,r in src['cobalt'].items()}
    fits=list(alternatives(src['cesium'],stage['rows'],grid,counts,clock['mle_Bq'],len(missing)))
    summary={}
    for key in grid:
        def span(field):
            values=[r['profiles'][key][field] for r in fits]
            return [min(values),max(values)]
        summary[key]={name:span(name) for name in ('co_fraction','co_Bq','cs_Bq','relative_likelihood')}
    save(folder/'COMPLETE.json',dict(kind=KIND,producer=producer,declaration=declaration,delayed=bind(path),
         positions_mm=src['positions_mm'],observed_counts=counts,clock=clock,missing=missing,
         categories=['marked','unmarked','no_trigger'],fits=fits,summary=summary,
         maximizers=sorted({k for r in fits for k in r['maximizers']}),
         fixed_positions=src['fixed_bank']['retained'],finite_positions=src['finite_calibration']['retained'],
         scope=cfg['scope'],status='fixed_bank_single_view_count_stop'))
    print(len(fits),summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    folder=args.output.resolve()
    W.require(folder.is_relative_to(W.ROOT/'.local'),'Keep private estimates under .local.')
    run(bind(args.declaration),folder)
