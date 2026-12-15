"""Weighted off-axis Co-60 parents in the original continuous exposures."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from gegi_continuous_source_clock import W, bind, bound, integrated_seconds, read, save

KIND = 'gegi_weighted_source_clock_v1'
STORE = 'offaxis'


def bank(position, groups, donor):
    """Preserve the entire denominator, with one delayed pulse per positive decay."""
    n = position['initial_parent_count']
    weights, marks = [], []
    with bound(position['records']).open('rb') as rows:
        for i,line in enumerate(rows):
            row = json.loads(line)
            ev = row['transport_event']
            weight = row['target_over_proposal']
            identity = position['id'],i
            W.require(row['original_identity']==[donor,i] and ev['event_id']==row['parent_id']==i
                      and math.isfinite(weight) and weight>0 and ev['vertex']['time']==0,
                      'Keep the original decay, proposal weight and relative clock.')
            weights.append(weight)
            if not ev['steps']:
                W.require(not ev['pulse_groups'] and identity not in groups,'A physical zero has no current.')
                continue
            item = groups.pop(identity)
            group = item['group']
            pulse, = ev['pulse_groups']
            steps = {s['raw_row_index']:s for s in ev['steps']}
            delay = pulse['origin_time_ns']
            W.require(group['source_parent_identity']==list(identity) and group['pulse_group']==pulse
                      and group['transport_parent_origin_absolute_ns']==0 and group['group_origin_time_ns']==delay
                      and delay>=0 and group['native_input_clock']=='parent_relative_ns'
                      and group['steps']==[steps[j] for j in pulse['row_indices']],
                      'Bind the full Ge group in pulse order, preserving onset and parent.')
            marks.append(dict(store=STORE,parent=list(identity),event_id=group['event_id'],
                              group_id=group['group_id'],input_sha256=item['input_sha256'],
                              delay_ns=delay,mass=weight/n))
    positive = math.fsum(m['mass'] for m in marks)
    census = position['census']
    W.require(len(weights)==n and len(marks)==census['nonzero_parents']==census['groups']
              and n-len(marks)==census['zero_parents'] and 0<positive<=1
              and math.isclose(positive,census['hit_probability_estimate'],rel_tol=1e-14),
              'A weighted library needs valid absolute mass over all original parents.')
    return dict(position_mm=position['source_position_global_mm'],n=n,weights=weights,marks=marks,
                zero=n-len(marks),positive_mass=positive,quiet_mass=1-positive)


def prepare(declaration, folder):
    cfg = read(declaration)
    clock = read(cfg['clock'])
    matrix = read(clock['matrix'])
    offset = read(read(clock['stores']['offset'])['plan'])
    original = read(offset['library'])
    plan = read(cfg['native_plan'])
    batch = read(plan['library'])
    transport = read(batch['transport'])
    guide = read(read(transport['prepared'])['declaration'])
    donor = read(guide['source'])
    W.require(cfg['kind']==KIND+'_declaration' and guide['clock']==cfg['clock']
              and guide['grid']==original['declaration'] and guide['orientation']=='balanced_offaxis'
              and plan['importance_batch'] and batch['transport']==cfg['transport']
              and offset['native_channels']==plan['native_channels']
              and offset['native_response_identity']==plan['native_response_identity']
              and offset['transport_geometry']['sha256']==plan['transport_geometry']['sha256']
              and guide['source'] not in original['blocks'] and STORE not in clock['stores'],
              'Use a separate off-axis emission donor with the original continuous detector.')
    groups = {tuple(item['source_parent_identity']):item for item in plan['groups']}
    W.require(len(groups)==len(plan['groups']),'Keep each positive parent exactly once.')
    originals = {lib['library_id']:lib for lib in map(read,original['blocks'])}
    banks = {}
    for item,ref in zip(guide['positions'],transport['positions'],strict=True):
        name = item['bank']
        lib = originals[name]
        pos = read(ref)
        meta = read(pos['reference'])
        W.require(name not in banks and not clock['co'][name]['marks']
                  and pos['id']==item['id']=='guided-'+name and pos['reference']==item['reference']
                  and pos['source_position_global_mm']==lib['source_position_global_mm']
                  and meta['source_contract']==lib['source_contract']
                  and meta['model_contract']==lib['model_contract']==donor['model_contract']
                  and meta['coordinate_transform']==lib['coordinate_transform']==donor['coordinate_transform']
                  and pos['initial_parent_count']==donor['initial_parent_count']
                  and pos['census']==plan['census'][pos['id']],
                  'Only replace an empty bank at its original local pose.')
        banks[name] = bank(pos,groups,donor['library_id'])
    W.require(not groups and sum(b['n'] for b in banks.values())==plan['initial_parent_count'],
              'Account for every guided group and physical zero.')
    updates = []
    for key,view in clock['views'].items():
        end = view['observation']['watermark_ns']
        for point,old in view['cobalt'].items():
            name = old['bank']
            if name not in banks:
                continue
            W.require(matrix['roster'][point][view['pose']]==name and old['decay_per_ns']==0
                      and not old['means'] and old['known']==old['unavailable']==0,
                      'Use the original empty cell and constant Co activity.')
            marks = banks[name]['marks']
            caps = [min(clock['exposure_ns'],max(0.,end-m['delay_ns'])) for m in marks]
            means = [old['rate_per_s']*integrated_seconds(t,0.)*m['mass']
                     for t,m in zip(caps,marks,strict=True)]
            updates.append(dict(view=key,point=point,bank=name,end_birth_ns=caps,
                                means=means,expected_deposits=math.fsum(means)))
    W.require({u['bank'] for u in updates}==banks.keys(),'All added banks must enter a measured view.')
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'prepared.json',dict(kind=KIND,status='weighted_deposit_clock',producer=bind(Path(__file__)),
         declaration=declaration,clock=cfg['clock'],native_plan=cfg['native_plan'],banks=banks,
         updates=updates,scope=cfg['scope']))


def attach(prepared, native, folder):
    """Split the new processes by availability once the charge response is sealed."""
    data = read(prepared)
    result = read(native)
    plan = read(data['native_plan'])
    clock = read(data['clock'])
    W.require(data['kind']==KIND and result['plan']==data['native_plan']
              and result['native_response_identity']==plan['native_response_identity']
              and result['new_field_solve'] is False and result['census']==plan['census'],
              'Use the declared sealed native response.')
    records = {tuple(r['source_parent_identity']):r for r in result['records']}
    W.require(len(records)==len(result['records'])==len(plan['groups']),'Keep all native outcomes.')
    for name,b in data['banks'].items():
        for mark in b['marks']:
            row = records.pop(tuple(mark['parent']))
            W.require(all(mark[k]==row[k] for k in ('event_id','group_id','input_sha256')),
                      'A guided pulse must carry its original native identity.')
            mark.update(qualified=row['native_qualified'],native_status=row['native_status'])
        clock['co'][name] = b
    W.require(not records,'Unmatched native groups.')
    clock['stores'][STORE] = native
    for edit in data['updates']:
        view = clock['views'][edit['view']]
        point = edit['point']
        law = view['cobalt'][point]
        pairs = list(zip(edit['means'],clock['co'][law['bank']]['marks'],strict=True))
        known = math.fsum(v for v,m in pairs if m['qualified'])
        missing = math.fsum(v for v,m in pairs if not m['qualified'])
        law.update(known=known,unavailable=missing,no_missing=math.exp(-missing),
                   end_birth_ns=edit['end_birth_ns'],means=edit['means'])
        view['expected_unavailable'][point] = missing+view['background']['unavailable']
    clock.update(status='weighted_continuous_clock',base_clock=data['clock'],weighted_inputs=prepared,
                 producer=bind(Path(__file__)),scope=data['scope'])
    folder.mkdir(parents=True,exist_ok=True)
    save(folder/'COMPLETE.json',clock)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--declaration',type=Path)
    group.add_argument('--prepared',type=Path)
    parser.add_argument('--native',type=Path)
    args = parser.parse_args()
    if args.declaration:
        prepare(bind(args.declaration),args.output.resolve())
    else:
        W.require(args.native is not None,'Supply the native completion.')
        attach(bind(args.prepared),bind(args.native),args.output.resolve())
