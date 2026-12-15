"""Exact activity-fraction cells for the original paired count-stop clocks."""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import Counter
from pathlib import Path

import gegi_prompt_mixed_position as prompt

model = prompt.model
W, read, bind, save = model.W, model.read, model.bind, model.save
KIND = 'gegi_common_readout_fraction_v1'


def inputs(declaration):
    cfg = read(declaration)
    single = read(cfg['single'])
    source = read(single['declaration'])
    spectra = read(read(source['results']['clock_spectra'])['declaration'])
    early, activity = read(cfg['prompt']), read(cfg['activity'])
    anchor = read(read(activity['declaration'])['reference'])
    base = read(anchor['declaration'])
    report = read(base['acquisition'])
    observed = anchor['observed']
    done = read(early['native'])
    plan = read(done['plan'])
    batch = read(plan['library'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['domain']==[0,1]
              and spectra['prompt']==cfg['prompt'] and spectra['activity']==cfg['activity']==read(early['declaration'])['activity']
              and source['acquisition']==base['acquisition'] and source['archive']==base['archive']
              and early['positions_mm']==single['outcome']['positions_mm']==anchor['positions_mm']
              and early['observed']['counts']==observed['counts']
              and [r['id'] for r in observed['rows']]==single['outcome']['trigger_ids']
              and [r['id'] for r in observed['rows'] if r['decision']=='candidate']==single['outcome']['candidate_ids']
              and early['producer']==bind(Path(prompt.__file__)) and anchor['producer']==bind(Path(model.__file__))
              and base['confidence']==.95 and base['replicates']==19
              and base['statistic']=='squared_euclidean_distance_to_pooled_count_centroid'
              and base['mark']=='accepted_card_any_x_collecting_strip_1_through_8'
              and batch['live_time_ns']==report['live_time_ns'] and batch['declaration']==early['declaration']
              and done['native_response_identity']==read(read(base['cobalt'])['native'])['native_response_identity']
              and report['readout']['producer_sha256']==model.stream.PRODUCER_SHA256,
              'Keep the same observation, physical inputs and conditional readout model.')
    old, banks, layout, grid = model._banks(base)
    W.require(grid==early['positions_mm'] and all(t>=report['live_time_ns'] for row in old for t,_ in row),
              'The original pre-prompt cesium samples must be outside the readout.')
    cs, unknown = prompt._bank(done,plan,batch,layout)
    return base, report, early, activity, cs, unknown, banks, layout


def clock(report, seed, i):
    # Recover the uniform thresholds discarded by the frozen two-assignment model.
    times, flags, parents = model._clock(report,seed,i)
    rng = model.np.random.Generator(model.np.random.PCG64([seed,i]))
    rng.random(len(times)-1)
    levels = rng.random(len(times))
    rates = [s['activity_Bq'] for s in report['identity']['source_config']['sources']]
    W.require(model.np.array_equal(flags,levels<rates[0]/sum(rates))
              and model.np.array_equal(parents,rng.random(len(times))),'Keep the paired isotope and parent uniforms.')
    return times, levels, parents


def arrivals(draw, bank, live, unknown=None):
    times, levels, u = draw
    rows = []
    for j,(t,x) in enumerate(zip(times,u,strict=True)):
        parent = int(x*len(bank))
        for group,(delay,signal) in enumerate(bank[parent]):
            onset = float(t)+delay
            if onset<live:
                rows.append(dict(level=float(levels[j]),ordinal=j,parent=parent,group_index=group,onset_ns=onset,
                                 missing=None if signal is not None else unknown[parent,group]))
    return sorted(rows,key=lambda r:r['level'])


def state_id(i, key, n_co, n_cs):
    # At fixed clock and position, remaining Co arrivals form a suffix and
    # included Cs arrivals form a prefix. The latter is shared by all positions.
    return f"{i}/{key if n_co else 'no-Co'}/{n_co}/{n_cs}"


def verify(row, i, key, f, levels, active, n_co):
    previous = read(row['previous'])
    old = previous['value']
    W.require(previous['key']==key and previous['index']==i==row['index']
              and old['cs_parents']==int((levels<f).sum()) and old['groups_in_window']==n_co
              and old['parents']==len(levels) and row['active_cs']==active,
              'Changed paired stream or archived signal membership.')
    if any(r['missing'] is not None for r in active):
        W.require(row['status']=='unavailable' and row['counts'] is None,'Keep each missing cesium response.')
        return
    ref = row['record'] if active else row['previous']
    item = read(ref)
    val = item['value']
    W.require(row['status']==('simulated' if active else 'reused') and val['counts']==row['counts']
              and val['groups_in_window']==n_co+len(active) and val['cs_parents']==old['cs_parents']
              and item.get('numpy_version',model.np.__version__)==model.np.__version__
              and (not active or (item['previous']==row['previous'] and item['active_cs']==active)),
              'Preserve complete reference counts at both original fractions.')
    return ref


def prepare(declaration, folder):
    base, report, early, activity, cs, unknown, banks, _ = inputs(declaration)
    live = report['live_time_ns']
    rates = activity['activities_Bq']
    fractions = {a:r[0]/sum(r) for a,r in rates.items()}
    paths = {k:[] for k in banks}
    jobs, saved, gaps, clocks = {}, {}, {}, []
    checks = Counter()
    for i in range(base['replicates']):
        draw = clock(report,base['random_seed'],i)
        ca = arrivals(draw,cs,live,unknown)
        cl = [r['level'] for r in ca]
        missing = [r for r in ca if r['missing'] is not None]
        clocks.append(dict(index=i,noise_seed=base['noise_seed_base']+i,cs=ca,co={}))
        for key,co in banks.items():
            hits = arrivals(draw,co,live)
            clocks[-1]['co'][key] = hits
            levels = [r['level'] for r in hits]
            def counts(f):
                return len(hits)-bisect_left(levels,f),bisect_left(cl,f)
            cells = []
            for f in sorted(set(cl+levels+[1.])):
                n_co,n_cs = counts(f)
                token = state_id(i,key,n_co,n_cs)
                cells.append([f,token])
                if missing and missing[0]['level']<f:
                    gaps[token] = [r for r in missing if r['level']<f]
                else:
                    jobs.setdefault(token,dict(index=i,key=key,upper=f,groups=n_co+n_cs))
            paths[key].append(cells)
            for name,f in fractions.items():
                n_co,n_cs = counts(f)
                row = early['pairs'][name][key][i]
                active = sorted(({k:v for k,v in r.items() if k!='level'} for r in ca[:n_cs]),
                                key=lambda r:(r['ordinal'],r['group_index']))
                ref = verify(row,i,key,f,draw[1],active,n_co)
                checks[row['status']] += 1
                # Before the early-Cs extension, every Cs group arrived late.
                saved[state_id(i,key,n_co,0)] = row['previous']
                if ref:
                    saved[state_id(i,key,n_co,n_cs)] = ref
    W.require(dict(checks)==early['summary'],'Account for all old comparisons including missing ones.')
    reuse = {k:saved[k] for k in list(jobs) if k in saved}
    for k in reuse:
        jobs.pop(k)
    totals = dict(cells=sum(len(c) for p in paths.values() for c in p),unique=len(jobs)+len(reuse)+len(gaps),
                  pending=len(jobs),reused=len(reuse),unavailable=len(gaps),original=dict(checks))
    result = dict(kind=KIND+'_plan',producer=bind(Path(__file__)),declaration=declaration,
                  positions_mm=early['positions_mm'],counts=early['observed']['counts'],summary=totals,
                  numpy_version=model.np.__version__,clocks=clocks,noise_seed_base=base['noise_seed_base'],
                  anchors=fractions,paths=paths,jobs=jobs,reused=reuse,unavailable=gaps,
                  convention='[0, first upper], then (previous upper, upper]. Each switch moves one whole parent.')
    save(folder/'plan.json',result)
    print(totals,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    W.require(root.is_relative_to(W.ROOT/'.local') and not (root/'plan.json').exists(),'Keep sealed plans local.')
    root.mkdir(parents=True,exist_ok=True)
    prepare(bind(args.declaration),root)
