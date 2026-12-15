"""Use a normalized finite voltage law from a whole-decay importance bank.

E[f(V)] = f(0) + E_q[w (f(V) - f(0))]. Each positive-deposit atom
gets w/N, and their complement belongs to zero input. This identity uses
the known unit mass, never a division by the sample sum of weights. Unknown
responses keep their own atoms. Invalid finite masses remain unavailable.
"""
from __future__ import annotations

from bisect import bisect_right
from contextlib import closing
import json
import math
import sqlite3

import numpy as np

import gegi_digital_readout as digital
import gegi_event_store as storage
import gegi_guided_cobalt as cobalt
import gegi_pulse_stream as pulse

W = cobalt.W
bound = cobalt.bound


def _read(item):
    return W.read(bound(item))


def _uniforms(roster):
    """Recover independent uniforms from the *prior* stock, in RNG order.

    Conditional on the prior stock count these times are independent of the
    entire new-parent proposal. The Palm insertions use a different stream.
    No stock nucleus enters the physical population. Noise is reweighted
    conditional on its actual original donor, including the original stock.
    """
    sampling = roster['importance_sampling']
    prior = _read(sampling['prior_roster'])
    inv, = prior['inventories']
    census, = prior['inventory_counts']
    W.require(prior['kind']=='gegi_saved_inventory_and_parent_population_roster_v1'
              and sampling['prior_generation']['external_prior_reuse'] is False
              and census['rng_entropy']==[roster['seed'],0,0x494E5654]
              and census['drawn_initial_daughter_deaths']==len(prior['initial_daughters']),
              'Only the complete unselected prior stock stream supplies auxiliary coordinates.')
    lo,hi = inv['decay_interval_ns']
    rate = inv['lambda_per_ns']
    mass = -math.expm1(-rate*(hi-lo))
    for i,d in enumerate(sorted(prior['initial_daughters'],key=lambda t:t['inventory_draw_ordinal'])):
        u = -math.expm1(-rate*(d['decay_absolute_ns']-lo))/mass
        W.require(i==d['inventory_draw_ordinal'] and d['inventory_id']==inv['id'] and 0<=u<1,
                  'Preserve every original prior index and invert its actual truncated decay law.')
        yield u


class GuidedBank:
    def __init__(self, binding, entry, target, moving, native, last):
        done = _read(binding)
        plan = _read(done['plan'])
        batch = _read(plan['library'])
        position = _read(entry['guided_deposits'])
        meta = _read(position['reference'])
        measure = target['measure']
        self.n = position['initial_parent_count']
        self.id = position['id']
        self.moving = moving
        W.require(plan.get('importance_batch') and batch['kind']==cobalt.KIND+'_native_batch'
                  and entry['guided_deposits'] in _read(batch['transport'])['positions']
                  and self.id==entry['id'] and self.n==measure['initial_parent_count']
                  and meta['source_contract']==measure['source_contract'] and meta['model_contract']==measure['model_contract']
                  and meta['coordinate_transform']==measure['coordinate_transform']
                  and plan['native_response_identity']==done['native_response_identity']==native['native_response_identity']
                  and plan['native_channels']==native['channels'] and done['new_field_solve'] is False,
                  'Use the complete paired bank at the exact moving source and detector identity.')
        with bound(position['records']).open('rb') as stream:
            records = [json.loads(line) for line in stream]
        self.atoms = {}
        self.edges = []
        masses = []
        for i,record in enumerate(records):
            ev = record['transport_event']
            W.require(i==record['parent_id']==ev['event_id'] and bool(ev['steps'])==bool(ev['pulse_groups']),
                      'Preserve every complete response atom.')
            if not ev['steps']:
                continue
            mass = record['target_over_proposal']/self.n
            masses.append(mass)
            self.edges.append(math.fsum(masses))
            self.atoms[i] = dict(mass=mass,groups=[],requested=ev['pulse_groups'],steps=ev['steps'])
        self.keys = list(self.atoms)
        self.hit = math.fsum(masses)
        W.require(len(records)==self.n and 0<self.hit<1 and len(self.atoms)==position['census']['nonzero_parents'],
                  'Require an available normalized response law without clipping or reweighting the bank.')
        dbpath = bound(done['plan']).parent/'native.sqlite'
        W.require(W.sha(dbpath)==done['artifacts']['native.sqlite'],'Retain the sealed native waveforms.')
        with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)) as db:
            store = object.__new__(storage.Store)
            store.path,store.db = dbpath,db
            seal = json.loads(db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()[0])
            W.require(seal==dict(plan_sha256=done['plan']['sha256'],records=done['records']),
                      'Preserve every completion and failure under this native plan.')
            for row in done['records']:
                sid,i = row['source_parent_identity']
                if sid!=self.id:
                    continue
                atom = self.atoms[i]
                g = atom['requested'][len(atom['groups'])]
                ev,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
                group = ev['input_group']
                by_id = {s['raw_row_index']:s for s in atom['steps']}
                W.require(group['source_parent_identity']==[self.id,i] and g['group_id']==row['group_id']
                          and group['steps']==[by_id[k] for k in g['row_indices']]
                          and group['group_origin_time_ns']==g['origin_time_ns']
                          and storage.sha(storage.encoded(group))==row['input_sha256']
                          and row['native_qualified']==(digital.terminal_contacts_complete(ev) and signals is not None),
                          'The waveforms must correspond to the exact time, steps and recorded native status.')
                response = pulse.prepare_native(signals,native['channels'],terminal_complete=True) if row['native_qualified'] else None
                atom['groups'].append((g['origin_time_ns'],response))
        W.require(all(len(a['groups'])==len(a['requested']) for a in self.atoms.values()),
                  'Keep every group of each complete parent.')
        self.unknown = [i for i,a in self.atoms.items() if any(w is None for _,w in a['groups'])]
        start = target['specification']['parent_birth_interval_ns'][0]
        first = start+min(t for a in self.atoms.values() for t,_ in a['groups'])
        self.support = dict(groups=position['census']['groups'],first_possible_ns=first,
            can_reach_window=bool(first<=last),deposits=entry['guided_deposits'],census=position['census'],
            zero_input_probability=1-self.hit,unknown_parent_ids=self.unknown,
            unknown_parent_mass=math.fsum(self.atoms[i]['mass'] for i in self.unknown))

    def marks(self,roster,*,conditional=None):
        # Under the original Palm correction m is uniform in 0..N-1. Splitting
        # its interval with an independent residual leaves U uniform on [0,1).
        # When no residual remains, keep m and correct that term explicitly.
        residuals = _uniforms(roster)
        ledger, terms = {}, []
        for old in roster['parents']:
            if old['source_id']!=self.moving:
                continue
            m = old['library_parent_id']
            W.require(0<=m<self.n and old['library_parent_mass']==1/self.n,'Retain uniform original marks.')
            r = next(residuals,None)
            if conditional is not None and r is not None:
                conditional.register(old,len(ledger),r)
            if r is None:
                key = m if m in self.atoms else None
                weight = self.n*(self.atoms[m]['mass'] if key is not None else
                                 (1-self.hit)/(self.n-len(self.atoms)))
                terms.append(math.log(weight))
            else:
                slot = bisect_right(self.edges,(m+r)/self.n)
                key = self.keys[slot] if slot<len(self.keys) else None
            ledger[old['population_parent_id']] = key
        return ledger,dict(prior_roster=roster['importance_sampling']['prior_roster'],
                           auxiliary_count=len(ledger)-len(terms),ordinal_only_count=len(terms),
                           log_mark_correction=math.fsum(terms))

    def add(self,key,times,origin,total):
        for delay,signal in self.atoms[key]['groups']:
            start = delay+origin
            if start>times[-1]:
                continue
            if signal is None:
                return False
            active = times>=start
            total[:,active] += pulse._sample_pulse(signal,times[active]-start)
        return True
