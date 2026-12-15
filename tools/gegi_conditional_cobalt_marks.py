"""Sequential proposal for complete Co decay marks at fixed parent clocks.

The original marginal Palm correction restores the ordinary Poisson process
with uniform auxiliary mark ordinals. A prior-only stock residual is uniform
independently of that whole process. In the specified supports its value alone
selects the conditional mark. This lets the original Palm density stay on its
own variables. The tilt is only a proposal. Both final ADC lanes use p/q.
"""
from __future__ import annotations

from bisect import bisect_right
import math

import numpy as np

import gegi_population_empty_start as start

W=start.W
shared=start.shared
KIND='gegi_anchor_mark_mixture_v1'


def setup(cfg,original,obs):
    spec=cfg['conditional_marks']
    prior=shared.read(W.ROOT,spec['reference'])
    previous=shared.read(W.ROOT,prior['declaration'])
    palm=shared.read(W.ROOT,spec['palm'])
    identity=obs['identity']
    W.require(spec['kind']==KIND and cfg['guided_native'] and 'conditional_marks' not in previous
              and all(previous[key]==cfg[key] for key in ('positions','reference','grid','moving_family','guided_native'))
              and spec['palm']==original['proposal'] and spec['observation']==original['observation']==palm['observation']
              and prior['archive']==identity['archive'] and prior['selected_original_trigger_ids']==identity['selected_original_trigger_ids']
              and 0<spec['physical_mass']==palm['epsilon']<1,
              'Reuse the original paired results, Palm law, time supports and exact measured group.')
    windows=[]
    indices=np.asarray(identity['union_sample_indices'])
    for event,support in zip(identity['events'],palm['support_evidence']['anchor_supports'],strict=True):
        frames=np.arange(event['first_sample_index'],event['stop_sample_index'])
        slots=np.searchsorted(indices,frames)
        lo,hi=support['absolute_support_ns']
        W.require(event['original_trigger_id']==support['original_trigger_id']
                  and event['full_shape']==[34,len(frames)] and np.array_equal(indices[slots],frames)
                  and lo<=event['trigger_time_ns']<=hi and (not windows or windows[-1][1]<lo),
                  'Retain each complete ADC window and its disjoint original support.')
        windows.append((lo,hi,event['original_trigger_id'],slots))
    return prior,windows


class MarkGuide:
    def __init__(self,spec,bank,obs,windows):
        self.floor=spec['physical_mass']
        self.bank=bank
        self.obs=obs
        self.windows=windows
        self.active={}
        self.choices=[]
        self.keys=[None,*bank.keys]
        self.p=[1-bank.hit,*(bank.atoms[k]['mass'] for k in bank.keys)]

    def register(self,parent,ordinal,u):
        t=parent['parent_birth_absolute_ns']
        for lo,hi,tid,slots in self.windows:
            if lo<=t<=hi:
                self.active[parent['population_parent_id']]=(ordinal,u,tid,slots)
                return

    def choose(self,index,old,previous,mean):
        ordinal,u,tid,slots=self.active[index]
        t=old['parent_birth_absolute_ns']
        times=self.obs['absolute_sample_times_ns'][slots]
        codes=self.obs['codes'][:,slots]
        prefix=mean[:,slots]
        scores=[]
        for k in self.keys:
            if k in self.bank.unknown:
                scores.append(None)
                continue
            candidate=prefix.copy()
            if k is not None:
                W.require(self.bank.add(k,times,t,candidate),'A declared known guide lost a native group.')
            scores.append(start._cell(codes,candidate))
        # Shift before exponentiation. Unknowns retain floor*p and contribute
        # no invented voltage. A real zero response is a scored physical atom.
        peak=max(v for v in scores if v is not None)
        scaled=[0. if v is None else p*math.exp(v-peak) for p,v in zip(self.p,scores,strict=True)]
        z=math.fsum(scaled)
        q=[self.floor*p+(1-self.floor)*w/z for p,w in zip(self.p,scaled,strict=True)]
        total=math.fsum(q)
        W.require(math.isclose(total,1.,rel_tol=1.e-14) and min(q)>0,'The complete mark proposal must normalize.')
        q=[w/total for w in q]
        edges=[math.fsum(q[:i]) for i in range(1,len(q))]
        slot=bisect_right(edges,u)
        chosen=self.keys[slot]
        self.choices.append(dict(population_index=index,original_trigger_id=tid,origin_ns=t,
            original_ordinal=old['library_parent_id'],prior_draw_ordinal=ordinal,prior_uniform=u,
            previous_parent=previous,selected_parent=chosen,selected_index=slot,
            selected_known=scores[slot] is not None,log_correction=math.log(self.p[slot])-math.log(q[slot]),
            prefix_sha256=start.joint.known._array_sha(prefix),log_adc=scores,proposal_mass=q))
        return chosen

    def finish(self,aux):
        W.require(len(self.choices)==len(self.active),'Preserve every eligible arrival in chronological order.')
        extra=math.fsum(c['log_correction'] for c in self.choices)
        return dict(aux,ordinal_log_correction=aux['log_mark_correction'],
            log_mark_correction=aux['log_mark_correction']+extra,
            conditional=dict(kind=KIND,physical_mass=self.floor,keys=self.keys,target_mass=self.p,
                             choices=self.choices,log_correction=extra))
