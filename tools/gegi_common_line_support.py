"""Joint line support from whole-decay histories under the original count stop."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from scipy.special import betaincinv

from gegi_isolated_line_response import W, bind, bound, read, save

KIND = 'gegi_common_line_support_v1'
CS = 'Ba137_661.7'
CO = ('Ni60_1173.239','Ni60_1332.514')


def classify(event, definitions, live):
    """Follow emitted line photons through their descendants, including passive scatters."""
    tracks = {t['trackid']:t for t in event['tracks']}
    W.require(len(tracks)==len(event['tracks']),'Keep distinct particle identities within a parent.')
    origins = {}
    for line in definitions:
        lo,hi = line['window_keV']
        selected = [p for p in event['decay_photons'] if lo<=p['energy_keV']<=hi]
        W.require(len(selected)==event['line_photon_counts'][line['name']],'Preserve the original line definition.')
        for photon in selected:
            # The Co transport also records secondary photons in diagnostic windows.
            if 'radioactivedecay' not in photon['creation_process'].lower():
                continue
            tid = photon['track_id']
            birth = tracks[tid]
            W.require(birth['particle']==22 and birth['raw_row_index']==photon['raw_row_index']
                      and birth['ekin']*1000==photon['energy_keV'] and tid not in origins,
                      'Use the recorded birth of each emitted photon.')
            origins[tid] = line['name']
    def label(step):
        tid = step['track_id']
        seen = set()
        while tid:
            if tid in origins:
                return origins[tid]
            if tid not in tracks or tid in seen:
                return 'unknown'
            seen.add(tid)
            tid = tracks[tid]['parent_trackid']
        return 'other'
    steps = {s['raw_row_index']:s for s in event['steps']}
    W.require(len(steps)==len(event['steps']) and
              math.isclose(math.fsum(s['energy_keV'] for s in steps.values()),event['truth_edep_keV'],rel_tol=1e-12),
              'Keep the full positive germanium energy.')
    groups = []
    for group in event['pulse_groups']:
        records = [steps.pop(i) for i in group['row_indices']]
        onset = group['origin_time_ns']
        W.require(min(s['time_ns'] for s in records)==onset>=0,'Keep the parent-relative clock.')
        if onset>=live:
            continue
        times,energy = {},defaultdict(list)
        for step in records:
            W.require(step['raw_table']=='stp/germanium' and step['energy_keV']>0,'Require positive Ge steps.')
            t = step['time_ns']
            if t<live:
                name = label(step)
                times[name] = min(times.get(name,t),t)
                energy[name].append(step['energy_keV'])
        groups.append(dict(onset_ns=onset,group_id=group['group_id'],first_ns=times,
                           deposit_keV={k:math.fsum(v) for k,v in energy.items()}))
    W.require(not steps,'Assign each recorded step to its original group once.')
    return groups


def banks(cfg, early, live):
    native = read(early['native'])
    batch = read(read(native['plan'])['library'])
    cs = read(cfg['cesium'])
    lines = cs['source_contract']['diagnostic_lines']
    W.require(batch['reference']==cfg['cesium'] and batch['live_time_ns']==live and [r['name'] for r in lines]==[CS],
              'Use all archived Cs parents and the original recording duration.')
    status = {(r['event_id'],r['original_group_id']):r['native_status'] for r in native['records']}
    rows = {}
    n = 0
    for ref in batch['blocks']:
        block = read(ref)
        W.require(block['offset']==n,'Keep every block in original order.')
        for item in block['positive']:
            e = item['event']
            if e is None:
                W.require(min(item['delays_ns'])>=live,'A potentially active parent needs a transport history.')
                continue
            i = n+item['local_id']
            W.require(e['event_id']==item['local_id'] and i not in rows,'Keep the Cs parent index.')
            rows[i] = classify(e,lines,live)
            for g in rows[i]:
                g['native'] = status.pop((i,g['group_id']))
        n += block['parents']
    W.require(n==batch['census']['parents'] and not status,'Keep all Cs parents and native failures.')
    result = {'cs':(n,rows)}
    co = read(cfg['cobalt'])
    base = read(co['declaration'])
    case = read(read(read(co['native'])['plan'])['library'])
    for binding in [base['reference_library'],*case['blocks']]:
        data = read(binding)
        key = data['library_id']
        lines = data['source_contract']['diagnostic_lines']
        W.require([r['name'] for r in lines]==list(CO) and data['source_position_global_mm']==early['positions_mm'][key],
                  'Keep both original cobalt lines at the correct location.')
        rows = {}
        n = 0
        with bound(data['records']).open('rb') as stream:
            for raw in stream:
                row = json.loads(raw)
                e = row['transport_event']
                W.require(row['source_parent_identity']==[key,n] and e['event_id']==n,'Preserve each Co parent.')
                if e['steps']:
                    rows[n] = classify(e,lines,live)
                n += 1
        W.require(n==data['initial_parent_count'] and len(rows)==data['census']['nonzero_parents'],
                  'Keep complete Co populations including silent parents.')
        result[key] = n,rows
    return result


def probabilities(bank, names, live, last, *, possible=False, both=False):
    """Earliest qualifying step per parent, or the later first step of two distinct lines."""
    n,rows = bank
    times = []
    for groups in rows.values():
        first = [min((t for g in groups for k,t in g['first_ns'].items()
                      if k==name or possible and k=='unknown'),default=math.inf) for name in names]
        t = max(first) if both else min(first)
        if t<live:
            times.append(t)
    return dict(capable=len(times),ordinary=math.fsum(min(1.,(live-t)/last) for t in times)/n,
                final=sum(t<live-last for t in times)/n)


def law(prob, f, n):
    """The last birth is fixed. Counts are over parents, never over cards."""
    x,y = prob['ordinary']*f,prob['final']*f
    logq = math.log1p(-x)
    p0 = math.exp((n-1)*logq)*(1-y)
    p1 = math.exp((n-2)*logq)*((n-1)*x*(1-y)+(1-x)*y)
    return dict(mean=(n-1)*x+y,none=p0,one=p1,at_least_one=1-p0,at_least_two=max(0.,1-p0-p1))


def together(a,b,f,n):
    def empty(x,y):
        return (1-y)*math.exp((n-1)*math.log1p(-x))
    x,y = a['ordinary']*f,a['final']*f
    u,v = b['ordinary']*(1-f),b['final']*(1-f)
    # A parent belongs to one isotope. The two no-hit events are dependent.
    return max(0.,math.fsum([1.,-empty(x,y),-empty(u,v),empty(x+u,y+v)]))


def linked(clocks, banks, live, positions):
    """Intervals with Ge deposits from both species in the same reference recording."""
    def levels(arrivals,bank,lines):
        hits = []
        for a in arrivals:
            group = bank[1][a['parent']][a['group_index']]
            birth = a['onset_ns']-group['onset_ns']
            if any(k in lines and birth+t<live for k,t in group['first_ns'].items()):
                hits.append(a['level'])
        return hits
    rows = []
    for clock in clocks:
        cs = levels(clock['cs'],banks['cs'],[CS])
        co = {k:levels(clock['co'][k],banks[k],CO) for k in positions}
        rows.append(dict(index=clock['index'],cs_after=min(cs,default=None),
                         co_through={k:max(v,default=None) for k,v in co.items()}))
    return rows


def run(declaration, folder):
    cfg = read(declaration)
    plan = read(cfg['plan'])
    source = read(plan['declaration'])
    early,activity = read(cfg['prompt']),read(cfg['activity'])
    base = read(read(read(activity['declaration'])['reference'])['declaration'])
    report = read(cfg['acquisition'])
    n = report['source']['initial_parents']
    live = report['live_time_ns']
    last = live-report['identity']['readout_tail_ns']
    W.require(cfg['kind']==KIND+'_declaration' and all(cfg[k]==source[k] for k in ('single','prompt','activity'))
              and all(cfg[k]==base[k] for k in ('acquisition','cobalt','cesium','confidence'))
              and plan['positions_mm']==early['positions_mm'] and len(plan['clocks'])==base['replicates']
              and report['identity']['source_config']['initial_state']['policy']=='new_parent_decays_empty_daughters_at_start'
              and n==activity['clock']['parent_count'] and last*1e-9==activity['clock']['last_birth_s'],
              'Preserve the original acquisition, response libraries and count stop.')
    data = banks(cfg,early,live)
    cs = data['cs']
    co = {k:data[k] for k in plan['positions_mm']}
    def prob(bank,names,**kw):
        return probabilities(bank,names,live,last,**kw)
    cs_law = dict(line=prob(cs,[CS]),possible=prob(cs,[CS],possible=True),
                  any=prob(cs,[CS,'unknown','other']),other=prob(cs,['other']))
    co_law = {k:dict(line=prob(v,CO),possible=prob(v,CO,possible=True),
                     cascade=prob(v,CO,both=True),cascade_possible=prob(v,CO,both=True,possible=True)) for k,v in co.items()}
    hits = cs_law['possible']['capable']
    # The early-capable indicator dominates every nonnegative birth time. Use
    # its one-sided binomial limit once for every f, without a pointwise scan.
    upper = float(betaincinv(hits+1,cs[0]-hits,cfg['confidence'])) if hits<cs[0] else 1.
    paired = linked(plan['clocks'],data,live,co)
    summary = {}
    for name,f in plan['anchors'].items():
        joint = {}
        for k,v in co_law.items():
            joint[k] = dict(cascade=law(v['cascade'],1-f,n),cascade_possible=law(v['cascade_possible'],1-f,n),
                            both_sources=together(cs_law['line'],v['line'],f,n),
                            both_possible=together(cs_law['possible'],v['possible'],f,n),
                            paired_both=sum(r['cs_after'] is not None and r['co_through'][k] is not None
                                            and r['cs_after']<f<=r['co_through'][k] for r in paired))
        summary[name] = dict(fraction=f,cs={k:law(v,f,n) for k,v in cs_law.items()},positions=joint,
                             cap_one=-math.expm1(n*math.log1p(-upper*f)) if upper*f<1. else 1.,
                             cap_two=law(dict(ordinary=upper,final=upper),f,n)['at_least_two'] if upper*f<1. else 1.)
    support = dict(n=n,last_birth_ns=last,live_ns=live,cs_parents=cs[0],cs_law=cs_law,co_law=co_law,
                   co_parents={k:v[0] for k,v in co.items()},cs_capable_upper=upper,
                   confidence=cfg['confidence'],assignments=summary,references=len(paired),scope=cfg['scope'])
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),
                                    support=support,paired=paired,positive_inputs={k:v[1] for k,v in data.items()}))
    print(cs_law,upper)
    for k,r in summary.items():
        print(k,r['cs']['line'],r['cap_one'],r['cap_two'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    args = parser.parse_args()
    path = args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),'Keep saved inputs local.')
    run(bind(path),path.parent)
