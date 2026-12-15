"""Separate initial Ba-137m stock prediction for the matched single-view clock."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from scipy.special import betaincinv

import gegi_common_line_support as line
from gegi_daughter_history_input import _parameters

W, bind, read, save = line.W, line.bind, line.read, line.save
KIND = 'gegi_common_inventory_support_v1'


def calibration(batch, native, library, live, stop):
    schedule = read(batch['schedule'])
    xyz = library['source_position_global_mm']
    lines = library['source_contract']['diagnostic_lines']
    starts = {k:v['start'] for k,v in schedule['views'].items()
              if v['start']['contract']['position_global_mm']==xyz}
    law = next(iter(starts.values()))['contract']
    inventory = _parameters(law['parameters'])
    W.require(starts and len(set(v['inventory_seed'] for v in starts.values()))==len(starts)
              and all(v['contract']==law and v['contract_sha256']==inventory.digest(law) for v in starts.values())
              and law==inventory.contract(law['parameters'],law['cs137_activity_Bq'],xyz)
              and batch['geometry']['sha256']==library['provenance']['transport_inputs']['geometry.gdml']['sha256'],
              'Keep independent initial deaths at the same detector and source coordinates.')
    roots = {r['event_id']:r for r in schedule['roots'] if r['acquisition_id'] in starts}
    W.require(len(roots)==sum(len(schedule['views'][k]['births_ns']) for k in starts)
              and all(r['source_id']==inventory.SOURCE_ID and r['source_position_global_mm']==xyz
                      and r['parent_decay_id'] is None and r['new_parent_decay_id'] is None
                      and r['absolute_decay_time_ns']==schedule['views'][r['acquisition_id']]['births_ns'][r['initial_daughter_id']]
                      for r in roots.values()),'Keep the initial inventory distinct from subsequent Cs births.')
    records = {(r['event_id'],r['original_group_id']):r for r in native['records'] if r['event_id'] in roots}
    delays = {}
    for e in batch['events']:
        idx = e['event_id']
        if idx not in roots:
            continue
        r = roots[idx]
        W.require(e['vertex']['time']==r['absolute_decay_time_ns'] and idx not in delays,
                  'Keep the original ion time and mark.')
        row = {}
        for group in line.classify(e,lines,math.inf):
            entry = records.pop((idx,group['group_id']))
            W.require(entry['source_parent_identity']==[r['acquisition_id'],r['initial_daughter_id']],
                      'Use the matching current qualification for each decay.')
            times = group['first_ns']
            def first(key,t):
                row[key] = min(row.get(key,t),t)
            first('any',group['onset_ns'])
            if not entry['native_qualified']:
                first('unknown_current',group['onset_ns'])
            if line.CS in times:
                first('line',times[line.CS])
            if 'unknown' in times:
                first('unknown_ancestry',times['unknown'])
        delays[idx] = row
    W.require(not records,'Retain every associated current.')
    n = len(roots)
    prompt = sum(r.get('line',math.inf)<live-stop for r in delays.values())
    return inventory,law,n,delays,prompt,sorted(starts)


def forecast(inv, law, n, delays, lower, support, case, rate):
    t,live = support['last_birth_ns'],support['live_ns']
    stock = inv.contract(law['parameters'],rate,law['position_global_mm'])
    deaths = inv.expected_initial_decays(stock,t)
    # Each daughter dies just once. Integrate the Poisson intensity up to
    # the last permissible death for each retained mark, including silent ions.
    means = {name:math.fsum(inv.expected_initial_decays(stock,min(t,live-row[name]))
                            for row in delays.values() if name in row and row[name]<live)/n
             for name in ('line','any','unknown_current','unknown_ancestry')}
    mu = means['line']
    p = math.exp(-mu)
    new = case['cs']['line']
    none = p*new['none']
    one = p*(new['one']+mu*new['none'])
    joint = {}
    for key,co in support['co_law'].items():
        co_line = line.law(co['line'],1-case['fraction'],support['n'])['at_least_one']
        joint[key] = (-math.expm1(-mu))*co_line+p*case['positions'][key]['both_sources']
    return dict(cs_activity_Bq=rate,initial_rate_per_s=stock['initial_mean_decay_rate_per_s'],
                expected_deaths=deaths,initial_means=means,initial_line_absent=p,
                initial_mean_lower=deaths*lower,initial_absent_upper=math.exp(-deaths*lower),
                missing_current_at_least_one=-math.expm1(-means['unknown_current']),
                combined_mean=mu+new['mean'],combined_none=none,combined_one=one,
                combined_at_least_two=1-none-one,both_sources=joint)


def run(declaration, folder):
    cfg = read(declaration)
    saved = read(cfg['line_support'])
    base = read(saved['declaration'])
    batch,native = read(cfg['batch']),read(cfg['native'])
    support = saved['support']
    library = read(base['cesium'])
    rates = read(base['activity'])['activities_Bq']
    W.require(cfg['kind']==KIND+'_declaration' and saved['producer']==bind(Path(line.__file__))
              and cfg['inventory_source']==bind(W.ROOT/'transport/gegi_source_inventory.py')
              and cfg['confidence']==support['confidence'] and read(native['plan'])['library']==cfg['batch']
              and native['native_response_identity']==read(read(base['prompt'])['native'])['native_response_identity'],
              'Use the original line prediction and nuclear and detector identities.')
    inv,law,n,delays,prompt,views = calibration(batch,native,library,support['live_ns'],support['last_birth_ns'])
    lower = float(betaincinv(prompt,n-prompt+1,1-cfg['confidence'])) if prompt else 0.
    assignments = {}
    for name,case in support['assignments'].items():
        r = rates[name]
        W.require(case['fraction']==r[0]/sum(r),'Retain both source activities.')
        assignments[name] = forecast(inv,law,n,delays,lower,support,case,r[0])
    result = dict(position_mm=law['position_global_mm'],anchors=views,deaths=n,positive=len(delays),
                  early_line=prompt,probability_lower=lower,confidence=cfg['confidence'],
                  feeding=law['parameters']['feeding_probability'],lifetime_ns=law['parameters']['mean_lifetime_ns'],
                  assignments=assignments,scope=cfg['scope'])
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),
                                    support=result,first_delays_ns=delays))
    print(n,len(delays),prompt,lower)
    for key,value in assignments.items():
        print(key,value['expected_deaths'],value['initial_means'],value['initial_mean_lower'],value['initial_absent_upper'])
    obs = read(base['single'])
    src = read(obs['declaration'])
    manifest = dict(kind='gegi_source_study_v1',title='Mixed lines with and without an initial barium inventory',
                    acquisition=dict(run_name=folder.name,report=base['acquisition'],candidate_archive=src['archive'],
                                     selected_original_trigger_ids=obs['outcome']['candidate_ids']),
                    source_model='finite_whole_parent_mixed_count_stop',
                    source_points=[dict(id=k,source_mm=v) for k,v in obs['outcome']['positions_mm'].items()],
                    artifacts=[dict(role='single_acquisition_outcome',kind=obs['kind'],
                                    title='Original empty-start recording',**base['single']),
                               dict(role='common_line_support',kind=saved['kind'],title='New Cs and Co decays',**cfg['line_support']),
                               dict(role='common_inventory_support',kind=KIND,title='Initial Ba prediction',**bind(folder/'COMPLETE.json'))],
                    stages=[],scope=cfg['scope'])
    save(folder/'study.json',manifest)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    args = parser.parse_args()
    path = args.declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),
              'Keep the comparison separate from the original measurement.')
    run(bind(path),path.parent)
