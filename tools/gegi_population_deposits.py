"""Conditional deposit coincidences from complete saved population histories."""
from __future__ import annotations

from bisect import bisect_left
import hashlib
from itertools import accumulate, combinations_with_replacement
import json
import math
import struct

import gegi_empirical_parent_history as empirical
import gegi_incident_finite_source as finite
import gegi_paired_log_moments as paired
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND='gegi_population_deposit_coincidence_v1'
COBALT='co60_point_decay_v1'
CESIUM='cs137_point_decay_v1'
CESIUM_FEATURES=('new_cs_ba137m_descendant','new_cs_other_ancestry','new_cs_direct_branch')
COBALT_ENERGY=('first_line','second_line','unknown_line_ancestry','other_cobalt_steps')
CESIUM_ENERGY=('new_cs_direct_branch','new_cs_ba137m_descendant','remaining_cs_ancestry')
CESIUM_LINKS=('cs_then_ba_same_occurrence','cs_then_ba_different_occurrences')
LINE_PATTERNS=('neither_line','first_line_only','second_line_only','same_parent_only',
               'different_parents_only','same_and_different_parents','unknown_line_ancestry')
COBALT_MATCH='co_shared_parent_given_resolved_pair'
COBALT_DRIFT=('co_drift_same_parent','co_drift_separate_parents','co_drift_unknown_line')
CESIUM_MATCH='cs_shared_parent_given_ordered_pair'
DESIGNATED='designated_source_deposit'
DESIGNATED_DRIFT='designated_deposit_in_active_group'
# Each population enters a conditional denominator once, including
# populations with both related and unrelated pairs.
PAIR_EVENTS={
    COBALT_MATCH:({'same_parent_only','same_and_different_parents'},{'different_parents_only'}),
    CESIUM_MATCH:({'cs_then_ba_same_occurrence'},{'cs_then_ba_different_occurrences','cs_then_initial_barium'}),
}
FEATURES=('no_deposit','multiple_histories','multiple_new_isotopes',
          'multiple_ion_photons_one_history','external_photon')
GROUP_FEATURES=('all_windows_occupied','multiple_histories_in_union','multiple_new_isotopes_in_union',
                'one_history_in_several_windows','one_history_in_all_windows')
SCOPE=('Every probability conditions on the complete original readout. Patterns can overlap. '
       'Errors describe numerical sampling at fixed libraries. A pattern does not identify the trigger cause.')


ANCHOR_STATES=('anchor_no_drift_zero_mean','anchor_tail_only','anchor_one_drift_history',
               'anchor_multiple_drift_histories')
MIXED_TIMING=('different_isotopes_in_drift','inventory_and_new_isotope_in_drift',
              'external_photon_and_new_isotope_in_drift')
DRIFT_STARTS=('anchor_drift_before_window','anchor_drift_in_window','anchor_drift_both_starts')
DRIFT_DEPOSITS=('drift_all_have_deposits','drift_none_have_deposits','drift_some_have_deposits')
DISJOINT='separate_drift_and_deposits'
TIMING=ANCHOR_STATES+DRIFT_STARTS+('anchor_overlapping_groups_within_history','drift_overlap_in_window')
GROUP_TIMING=('drift_overlap_in_union','drift_overlap_at_any_anchor','tail_only_at_any_anchor',
              'same_history_drift_at_multiple_anchors','pre_window_drift_at_any_anchor',
              'overlapping_groups_within_history_at_any_anchor')


def _sha_rows(rows):
    digest=hashlib.sha256()
    for row in rows:
        digest.update(struct.pack('<%dd'%len(row),*row))
    return digest.hexdigest()


def _timing_flags(observation,stream,read,times,anchors,sources,join):
    """Read the original aggregate once. Never reconstruct individual analog traces."""
    binding=stream.get('response') or stream.get('population_response')
    if not binding:
        return None
    # Responses can contain thousands of parent receipts. Drop each document
    # after reading this population instead of caching all of them in Control.
    saved=studies._document(read(binding,binary=True))
    mean=saved.get('saved_mean_V')
    record=saved['identity']
    if mean is None or record['unavailable_components']:
        return None
    W.require(record['population_roster']==stream['population_roster']
              and record['absolute_sample_times_ns_sha256']==observation['absolute_sample_times_ns_sha256']
              and record['full_shape']==observation['full_shape']==[len(mean),len(times)]
              and all(len(channel)==len(times) for channel in mean) and _sha_rows(mean)==record['mean_V_sha256'],
              'Use the full signed voltage array on the same original sample clock and population.')
    parents=record['new_parent_response']['parents']
    daughters=record['initial_daughter_responses']
    # Merge spans of the same occurrence before counting simultaneous histories.
    change=[0]*(len(times)+1)
    repeated=False
    origins={a:set() for a in anchors}
    occurrences={a:{} for a in anchors} if join else None
    ordered=sorted(origins)
    internal_overlap=set()
    earliest=dict.fromkeys(origins,math.inf)
    latest=dict.fromkeys(origins,-math.inf)
    for entries,key,kind,ordinal,family in (
            (parents,'parent_response','new_parent','population_parent_id','source_id'),
            (daughters,'daughter_response','initial_inventory','population_daughter_id','inventory_id')):
        for i,entry in enumerate(entries):
            spans=[]
            covered=set()
            for g in entry[key]['identity']['groups']:
                if g.get('status')!='available_parent_group' or 'native_last_knot_ns' not in g:
                    return None
                onset=g['applied_onset_absolute_ns']
                # The pulse sampler uses t-onset. A sample at the final knot
                # belongs to free decay. Do not round onset+duration to a bin.
                lo=bisect_left(times,onset)
                hi=bisect_left(times,g['native_last_knot_ns'],lo=lo,key=lambda t:t-onset)
                if lo<hi:
                    spans.append((lo,hi))
                    # Keep group starts before merging a parent's spans. The
                    # first recorded sample may be well after physical onset.
                    for a in ordered[bisect_left(ordered,lo):bisect_left(ordered,hi)]:
                        if join:
                            W.require(entry[ordinal]==i,'Keep each drifting response at its original population occurrence.')
                            occurrences[a].setdefault((kind,i,entry[family]),set()).add(g['original_group_id'])
                        if a in covered:
                            internal_overlap.add(a)
                        covered.add(a)
                        earliest[a]=min(earliest[a],onset)
                        latest[a]=max(latest[a],onset)
            for a in covered:
                origins[a].add(sources[entry['source_id']] if key=='parent_response' else None)
            if len(covered)>1:
                repeated=True
            end=0
            for lo,hi in sorted(spans):
                lo=max(lo,end)
                if lo>=hi:
                    continue
                change[lo]+=1
                change[hi]-=1
                end=hi
    active=list(accumulate(change))
    union=set()
    if repeated:
        union.add('same_history_drift_at_multiple_anchors')
    if internal_overlap:
        union.add('overlapping_groups_within_history_at_any_anchor')
    result=[]
    for event,a in zip(observation['events'],anchors,strict=True):
        if active[a]>1:
            pattern='anchor_multiple_drift_histories'
            union.add('drift_overlap_at_any_anchor')
        elif active[a]==1:
            pattern='anchor_one_drift_history'
        elif any(channel[a]!=0. for channel in mean):
            pattern='anchor_tail_only'
            union.add('tail_only_at_any_anchor')
        else:
            pattern='anchor_no_drift_zero_mean'
        flags={pattern}
        if a in internal_overlap:
            flags.add('anchor_overlapping_groups_within_history')
        if active[a]:
            first=times[event['union_columns'][0]]
            if earliest[a]<first:
                union.add('pre_window_drift_at_any_anchor')
                flags.add('anchor_drift_both_starts' if latest[a]>=first else 'anchor_drift_before_window')
            else:
                flags.add('anchor_drift_in_window')
        kinds=origins[a]
        isotopes=kinds-{None,empirical.PHOTON_SOURCE}
        if len(isotopes)>1:
            flags.add('different_isotopes_in_drift')
        if isotopes and None in kinds:
            flags.add('inventory_and_new_isotope_in_drift')
        if isotopes and empirical.PHOTON_SOURCE in kinds:
            flags.add('external_photon_and_new_isotope_in_drift')
        union.update(flags.intersection(MIXED_TIMING))
        if any(active[k]>1 for k in event['union_columns']):
            flags.add('drift_overlap_in_window')
            union.add('drift_overlap_in_union')
        result.append(flags)
    return [*result,union],([occurrences[a] for a in anchors] if join else None),saved.get('family_voltage_products')


def _population_stream(columns):
    _,pivot=max(((w+r['ln_normalized_numerator']-math.log(len(rows)),doc)
                 for _,w,rows,docs in columns for r,doc in zip(rows,docs,strict=True)
                 if r['ln_normalized_numerator'] is not None),key=lambda pair:pair[0])
    return columns,pivot


def _population_mean(stream,value,shared,projection,unit):
    """Conditional expectation on original, paired population draws."""
    columns,pivot=stream
    def signed(x):
        return ((1 if x>0 else -1),math.log(abs(x))) if x else (0,None)
    def scale(v,z):
        return (v[0],v[1]+z) if v[0] and z is not None else (0,None)

    # Center on an actual supported population to retain deviations too
    # small to change a rounded mean. Selection uses the original weights.
    anchor=value(pivot)
    local=[]
    for _,weight,rows,docs in columns:
        log_n=math.log(len(rows))
        local.append(paired._signed_sum(scale(signed(value(doc)-anchor),r['ln_normalized_numerator']-log_n)
                     for r,doc in zip(rows,docs,strict=True) if r['ln_normalized_numerator'] is not None))
    shift=paired._signed_sum(scale(v,col[1]) for v,col in zip(local,columns,strict=True))
    # Sum signed terms directly for the reported moment. Adding a
    # rounded shift back to its pivot can erase a small cancellation.
    sign,logabs=paired._signed_sum(
        scale(signed(value(doc)),math.fsum((w,r['ln_normalized_numerator'],-math.log(len(rows)))))
        for _,w,rows,docs in columns for r,doc in zip(rows,docs,strict=True)
        if r['ln_normalized_numerator'] is not None)
    variance=None
    groups={}
    for (sid,weight,rows,docs),site in zip(columns,local,strict=True):
        # For Y = the product, m = global mean, the influence at site j
        # is p_j [A(Y-m) - B(E_j[Y]-m)]. A and B each have mean one.
        offset=finite._signed_difference(site,shift)
        effects=[]
        for row,doc in zip(rows,docs,strict=True):
            d=finite._signed_difference(signed(value(doc)-anchor),shift)
            a=scale(d,row['ln_normalized_numerator'])
            b=scale(offset,row['ln_normalized_denominator'])
            effects.append(scale(finite._signed_difference(a,b),weight))
        groups.setdefault(None if shared else sid,[]).append(effects)
        if projection is not None:
            projection[sid]=(effects,{},1)
    for group in groups.values():
        n=len(group[0])
        denom=math.log(n)+math.log(n-1)
        for terms in zip(*group,strict=True):
            direction,z=paired._signed_sum(terms)
            if direction:
                variance=paired._logadd(variance,2.*z-denom)
    status,se,z=finite._mean_error(False,variance)
    return {'mean_'+unit:(sign*math.exp(logabs) or None) if sign else 0.,'sign':sign,'ln_abs_mean_'+unit:logabs,
            'numerical_integration':dict(status=status,standard_error=se,ln_standard_error=z)}


def _measure(streams,value,shared,projections,key,unit):
    projection={} if projections is not None else None
    first=_population_mean(streams['primary'],value,shared,projection,unit)
    second=_population_mean(streams['independent_check'],value,shared,None,unit)
    if projection:
        projections[key]=(first,projection)
    return dict(primary=first,independent_check=second)


def _voltage_products(observation,posterior,evidence,timing,shared,projections,designated):
    families=evidence[0]['primary'][0]['source_families']
    order=[[f['family_kind'],f['family_id']] for f in families]
    pairs=list(combinations_with_replacement(range(len(order)),2))
    selected=[f['specification'].get('associated_cs_source_id',f['family_id']) in designated for f in families]
    partitions={}
    if any(selected) and not all(selected):
        # Count the endpoints in the designated group. Keep the signed
        # interference within and across groups on each original draw.
        ownership=[int(selected[i])+int(selected[j]) for i,j in pairs]
        for count,label in enumerate(('other','cross','designated')):
            partitions[label]=tuple(i for i,n in enumerate(ownership) if n==count)
        partitions['net_designated']=partitions['designated']+partitions['cross']
    blocks=[(e['original_trigger_id'],len(e['union_columns'])) for e in observation['events']]
    if len(blocks)>1:
        blocks.append((None,len(observation['union_sample_indices'])))
    streams={}
    for lane,field in (('primary','log_probability'),('independent_check','independent_log_probability')):
        columns=[]
        for i,(point,record) in enumerate(zip(posterior,evidence,strict=True)):
            docs=[row[2] for row in timing[lane,i]]
            if any(d is None for d in docs):
                return dict(status='unavailable_saved_family_products',position_id=point['id'],lane=lane)
            W.require(all(d['kind']=='shared_source_voltage_products_v1' and d['families']==order
                         and d['absolute_sample_times_ns_sha256']==observation['absolute_sample_times_ns_sha256']
                         and d['channel_count']==observation['full_shape'][0]
                         and [(b['original_trigger_id'],b['sample_count']) for b in d['blocks']]==blocks
                         and all(len(b['terms_V2'])==len(pairs) for b in d['blocks']) for d in docs),
                      'Keep the same source families, original trigger windows and shared voltage samples.')
            columns.append((point['id'],point[field],record[lane][2]['rows'],docs))
        # All voltage terms in this lane have the same population weights.
        streams[lane]=_population_stream(columns)
    results=[]
    for i,(trigger,count) in enumerate(blocks):
        terms=[]
        def measure(term):
            def value(record):
                item=record['blocks'][i]
                if term is None:
                    return item['total_V2']
                if isinstance(term,tuple):
                    return math.fsum(item['terms_V2'][j] for j in term)
                return item['terms_V2'][term]
            return _measure(streams,value,shared,projections,('family_voltage',i,term),'V2')
        for j,pair in enumerate([*pairs,None]):
            terms.append(dict(family_indices=pair,**measure(j if pair is not None else None)))
        # A single existing pair needs no second projection or stored copy.
        grouped={label:dict(term_index=indices[0]) if len(indices)==1 else measure(indices)
                 for label,indices in partitions.items()}
        closure=max(abs(doc['blocks'][i]['closure_V2']) for columns,_ in streams.values()
                    for _,_,_,docs in columns for doc in docs)
        results.append(dict(original_trigger_id=trigger,sample_count=count,terms=terms,grouped=grouped,max_abs_closure_V2=closure))
    return dict(status='conditional_mean_square_voltage',families=order,blocks=results,
                designated_indices=[i for i,v in enumerate(selected) if v])


def _timing_rows(observation,evidence,read,join):
    clock=observation['shared_clock_and_adc_operator']
    indices=observation['union_sample_indices']
    times=[i*clock['sample_period_ns']+clock['adc_phase_ns'] for i in indices]
    anchors=[e['union_columns'][e['anchor_index']-e['first_sample_index']] for e in observation['events']]
    W.require(_sha_rows([times])==observation['absolute_sample_times_ns_sha256']
              and all(indices[k]==e['anchor_index'] and times[k]==e['trigger_time_ns']
                      for k,e in zip(anchors,observation['events'],strict=True)),
              'Keep the ordered original anchor columns on the shared sampling clock.')
    saved={}
    distinct=set()
    inventory=False
    for i,lanes in enumerate(evidence):
        for lane,record in lanes.items():
            families=record[0]['source_families']
            sources={f['family_id']:f['source_id'] for f in families if f['family_kind']=='new_parent'}
            distinct.update(sources.values())
            inventory=inventory or any(f['family_kind']=='initial_inventory' for f in families)
            rows=[]
            for stream in record[3]['rows']:
                flags=_timing_flags(observation,stream,read,times,anchors,sources,join)
                if flags is None:
                    return dict(status='unavailable_saved_response',position_index=i,lane=lane,population_id=stream['id']),{}
                rows.append(flags)
            saved[lane,i]=rows
    isotopes=distinct-{empirical.PHOTON_SOURCE}
    available=(len(isotopes)>1,inventory and bool(isotopes),empirical.PHOTON_SOURCE in distinct and bool(isotopes))
    return dict(status='saved_sample_timing_only',anchor_columns=anchors,anchor_states=list(ANCHOR_STATES),
                drift_start_states=list(ANCHOR_STATES[:2]+DRIFT_STARTS),
                mixed_origins=[k for k,ok in zip(MIXED_TIMING,available,strict=True) if ok],
                sample_count=len(times),interval='onset <= t and t - onset < native_last_knot_ns'),saved


def _cobalt_pair(evidence):
    """Only use the original closed birth-energy windows common to all libraries."""
    sources=[lib['source_contract'] for pair in evidence for lane in pair.values()
             for lib in lane[4] if lib['source_contract']['id']==COBALT]
    if not sources:
        return None
    lines=sources[0].get('diagnostic_lines',[])
    if (len(lines)!=2 or any(s.get('diagnostic_lines')!=lines for s in sources)
        or lines[0]['window_keV'][1]>=lines[1]['window_keV'][0]):
        return dict(status='unavailable_common_line_pair',source_id=COBALT)
    return dict(status='saved_birth_windows',source_id=COBALT,lines=lines,creation_process='RadioactiveDecay',
                patterns=list(LINE_PATTERNS))


def _line_tags(event,tracks,branches,pair):
    """Trace a deposited step to its emitted photon, never to a reconstructed energy."""
    photons={}
    for p in event['decay_photons']:
        photons.setdefault(p['track_id'],[]).append(p)
    tags={}
    for tid in set(branches.values())-{None}:
        track=tracks[tid]
        energy=1000.*track['ekin']
        for index,line in enumerate(pair['lines']):
            lo,hi=line['window_keV']
            if not lo<=energy<=hi:
                continue
            records=photons.get(tid,[])
            if (len(records)!=1 or records[0]['parent_track_id']!=track['parent_trackid']
                    or records[0]['time_ns']!=track['time'] or records[0]['energy_keV']!=energy
                    or not records[0].get('creation_process')):
                tags[tid]='unknown'
            elif records[0]['creation_process']==pair['creation_process']:
                tags[tid]=index
    return tags


def _line_pattern(hits):
    first,second,unknown=hits[0],hits[1],hits['unknown']
    if unknown:
        return 'unknown_line_ancestry'
    if not first:
        return 'second_line_only' if second else 'neither_line'
    if not second:
        return 'first_line_only'
    if first.isdisjoint(second):
        return 'different_parents_only'
    return 'same_parent_only' if len(first|second)==1 else 'same_and_different_parents'


def _energy_branch(source,tag,lineage,pair):
    """One exclusive branch per step. Presence flags can overlap."""
    if source==COBALT and pair:
        if tag in (0,1):
            return COBALT_ENERGY[tag]
        return 'unknown_line_ancestry' if tag=='unknown' else 'other_cobalt_steps'
    if source==CESIUM:
        return lineage if lineage in CESIUM_ENERGY else 'remaining_cs_ancestry'
    return None


def _mark(record,ordinal,lib,binding,pair):
    """Resolve descendants to a photon emitted directly along the nuclear chain."""
    parent=empirical._parent(record,ordinal,lib,binding)
    event=parent['transport_event']
    tracks={r['trackid']:r for r in event['tracks']}
    def ancestry(track):
        # Traverse from the original primary. A secondary photon produced
        # inside an electromagnetic shower does not start a new branch.
        chain=[]
        while track:
            chain.append(track)
            track=tracks[track]['parent_trackid']
        # The initial inventory is a different root. Only an explicit
        # ancestor of this step, never a delay or an energy, tags a daughter.
        lineage=None
        if parent['source_id']==CESIUM:
            if any(tracks[t]['particle']==1000561371 for t in chain[1:]):
                lineage='new_cs_ba137m_descendant'
            elif len(chain)>1 and abs(tracks[chain[-2]]['particle'])<1000000000:
                # A non-ion child of the Cs root, including its shower.
                # Do not assign ambiguous ion branches by exclusion.
                lineage='new_cs_direct_branch'
            else:
                lineage='new_cs_other_ancestry'
        for tid in reversed(chain):
            code=tracks[tid]['particle']
            if code<1000000000:
                return (tid if code==22 and tracks[tid]['parent_trackid'] else None),lineage
        return None,lineage
    origin=parent['parent_origin_absolute_ns']
    links={tid:ancestry(tid) for tid in {s['track_id'] for s in event['steps']}}
    branches={tid:b for tid,(b,_) in links.items()}
    tags=_line_tags(event,tracks,branches,pair) if pair and parent['source_id']==COBALT else {}
    steps=[]
    for group in parent['native_groups']:
        for step in group['expected_transport_steps']:
            branch,lineage=links[step['track_id']]
            tag=tags.get(branch)
            component=_energy_branch(parent['source_id'],tag,lineage,pair)
            steps.append((step['time_ns']-origin,branch,tag,lineage,group['original_group_id'],step['energy_keV'],component))
    return parent['record_source'],steps


def _marks(profile,libraries,read,cache,pair):
    tables={}
    for family,lib in zip(profile['source_families'],libraries,strict=True):
        binding=family['library']
        key=binding['sha256']
        if key not in cache:
            path=read(lib['records'],binary=True)
            with path.open(encoding='utf-8-sig') as stream:
                marks=[_mark(json.loads(line),i,lib,binding,pair) for i,line in enumerate(stream)]
            W.require(len(marks)==lib['initial_parent_count'],'Retain every original library mark including zeros.')
            cache[key]=marks
        tables[family['family_kind'],family['family_id']]=(binding,family['source_id'],cache[key])
    return tables


def _disjoint_order(windows):
    """Advance an earlier-window frontier once, even for nested sample spans."""
    ends=sorted(range(len(windows)),key=lambda i:windows[i][1])
    order=[]
    cursor=0
    for i in sorted(range(len(windows)),key=lambda i:windows[i][0]):
        start=cursor
        while cursor<len(ends) and windows[ends[cursor]][1]<windows[i][0]:
            cursor+=1
        if cursor:
            order.append((i,ends[start:cursor]))
    return order


def _cesium_links(order,roots,daughters,flags,union):
    earlier=set()
    for i,new in order:
        for j in new:
            earlier.update(roots[j])
        if not earlier:
            continue
        later=daughters[i]
        links=set()
        if later:
            if not earlier.isdisjoint(later):
                links.add('cs_then_ba_same_occurrence')
            if len(earlier)>1 or len(later)>1 or earlier!=later:
                links.add('cs_then_ba_different_occurrences')
        if 'initial_inventory' in flags[i]:
            links.add('cs_then_initial_barium')
        flags[i].update(links)
        union.update(links)


def _features(roster,read,tables,windows,pair,origins,order,rate_hits,*,drift=None,triggers=None):
    """Each roster occurrence counts once per window, even if a mark was drawn twice."""
    _,parents=read(roster['new_parent_roster'])
    W.require(parents['clock']==roster['clock']=='acquisition_absolute_ns',
              'Keep the acquisition clock for parent births and initial deaths.')
    counts=[0]*len(windows)
    energies=[{} for _ in range(len(windows)+1)]
    def deposit(block,key,component,value):
        block.setdefault(key,[]).append(value)
        if component is not None:
            block.setdefault((key,component),[]).append(value)
    isotopes=[set() for _ in windows]
    contributors_by_window=[set() for _ in windows]
    roots=[set() for _ in windows] if order else None
    daughters=[set() for _ in windows] if order else None
    flags=[set() for _ in windows]
    preceding=[set() for _ in windows] if drift is not None else None
    line_hits=[{0:set(),1:set(),'unknown':set()} for _ in range(len(windows)+1)] if pair else None
    drifting_lines=[{0:set(),1:set(),'unknown':set()} for _ in windows] if pair and drift is not None else None
    union=set()
    contributors=0
    for kind,entries,family,time,ordinal in (
        ('new_parent',parents['parents'],'source_id','parent_birth_absolute_ns','population_parent_id'),
        ('initial_inventory',roster['initial_daughters'],'inventory_id','decay_absolute_ns','population_daughter_id')):
        for index,row in enumerate(entries):
            binding,source,marks=tables[kind,row[family]]
            pid=row['library_parent_id']
            W.require(row[ordinal]==index and row['library']==binding and 0<=pid<len(marks),
                      'Keep separate original parent and inventory occurrences.')
            ref,steps=marks[pid]
            W.require(row['record_source']==ref and (not steps)==(row['deposition_status']=='zero_deposit'),
                      'Bind each occurrence to its original complete deposit record.')
            if not steps:
                continue
            hits={}
            # The initial stock time is already the sampled death. Never add
            # another daughter lifetime or shift an arrival onto a trigger.
            onset=row[time]
            for delay,branch,tag,lineage,gid,energy,component in steps:
                when=onset+delay
                seen=False
                for i,(lo,hi) in enumerate(windows):
                    if lo<=when<=hi:
                        deposit(energies[i],row[family],component,energy)
                        if not seen:
                            deposit(energies[-1],row[family],component,energy)
                        if preceding is not None and when<=triggers[i]:
                            occurrence=(kind,index,row[family])
                            preceding[i].add(occurrence)
                            if gid in drift[i].get(occurrence,()):
                                if DESIGNATED in rate_hits.get((kind,row[family]),()):
                                    flags[i].add(DESIGNATED_DRIFT)
                                    union.add(DESIGNATED_DRIFT)
                                if tag is not None:
                                    drifting_lines[i][tag].add(index)
                        if seen:
                            union.add('shared_step_in_overlapping_windows')
                        seen=True
                        if lineage:
                            flags[i].add(lineage)
                            union.add(lineage)
                            if lineage=='new_cs_direct_branch':
                                flags[i].add('new_cs_other_ancestry')
                                union.add('new_cs_other_ancestry')
                                if order:
                                    roots[i].add(index)
                            elif order and lineage=='new_cs_ba137m_descendant':
                                daughters[i].add(index)
                        photons=hits.setdefault(i,set())
                        if branch is not None:
                            photons.add(branch)
                        if tag is not None:
                            # The occurrence ID stays distinct across repeated library draws.
                            line_hits[i][tag].add(index)
                            line_hits[-1][tag].add(index)
            if not hits:
                continue
            contributors+=1
            for feature in rate_hits.get((kind,row[family]),()):
                union.add(feature)
                for i in hits:
                    flags[i].add(feature)
            if len(hits)>1:
                union.add('one_history_in_several_windows')
                # The earliest ending and latest starting windows certify
                # distinct deposits only when their sample spans are disjoint.
                if min(windows[i][1] for i in hits)<max(windows[i][0] for i in hits):
                    union.add('one_history_in_disjoint_windows')
            if len(hits)==len(windows):
                union.add('one_history_in_all_windows')
            for i,photons in hits.items():
                counts[i]+=1
                if origins:
                    contributors_by_window[i].add((kind,row[family]))
                if len(photons)>1:
                    flags[i].add('multiple_ion_photons_one_history')
                if kind=='initial_inventory':
                    flags[i].add('initial_inventory')
                    union.add('initial_inventory')
                elif source==empirical.PHOTON_SOURCE:
                    flags[i].add('external_photon')
                else:
                    isotopes[i].add(source)
    if drift is not None:
        # A second decay can use the very same library mark. The family and
        # the occurrence index, not that mark, tie drift to positive steps.
        for event,groups,deposited in zip(flags,drift,preceding,strict=True):
            active=groups.keys()
            if not active:
                continue
            if active<=deposited:
                event.add(DRIFT_DEPOSITS[0])
            elif active.isdisjoint(deposited):
                event.add(DRIFT_DEPOSITS[1])
                if deposited:
                    event.add(DISJOINT)
                    union.add(DISJOINT)
            else:
                event.add(DRIFT_DEPOSITS[2])
    for n,nuclei,features in zip(counts,isotopes,flags,strict=True):
        if not n:
            features.add('no_deposit')
        if n>1:
            features.add('multiple_histories')
        if len(nuclei)>1:
            features.add('multiple_new_isotopes')
    if all(counts):
        union.add('all_windows_occupied')
    if contributors>1:
        union.add('multiple_histories_in_union')
    if len(set().union(*isotopes))>1:
        union.add('multiple_new_isotopes_in_union')
    if order:
        _cesium_links(order,roots,daughters,flags,union)
    flags.append(union)
    for block in flags:
        if 'initial_inventory' in block and 'new_cs_ba137m_descendant' in block:
            block.add('new_and_initial_barium')
    if origins:
        # A family may arrive several times. Combine its occurrences within
        # each window before distinguishing a lone family from a mixture.
        families=set().union(*contributors_by_window)
        for block,active in zip(flags,[*contributors_by_window,families],strict=True):
            if not active:
                block.add('no_deposit')
            elif len(active)==1:
                block.add(origins[next(iter(active))]['alone'])
            else:
                block.add('multiple_deposit_families')
                block.update(origins[k]['shared'] for k in active)
        union.update(origins[k]['all_windows'] for k in set.intersection(*contributors_by_window))
    if pair:
        for block,hits in zip(flags,line_hits,strict=True):
            block.add(_line_pattern(hits))
    if drifting_lines is not None:
        # Require both lines at one anchor before taking the group union.
        # Each qualifying step belongs to a group in drift at that anchor.
        # The saved group waveform has no per-photon charge decomposition.
        for block,hits in zip(flags[:-1],drifting_lines,strict=True):
            state=_line_pattern(hits)
            if state in ('same_parent_only','same_and_different_parents'):
                block.add(COBALT_DRIFT[0])
            if state in ('different_parents_only','same_and_different_parents'):
                block.add(COBALT_DRIFT[1])
            if state=='unknown_line_ancestry':
                block.add(COBALT_DRIFT[2])
            union.update(block.intersection(COBALT_DRIFT))
    return flags,[{key:math.fsum(values) for key,values in block.items()} for block in energies]


def _plus(a,b):
    return None if a is None or b is None else a+b


def _rate_split(profile,mixed,rows,flags,logp,feature,active,project):
    """Conditional rate masses at fixed marks, before looking at a window."""
    grid=profile['points']
    prior=mixed['joint_rate_prior']['components']
    ids=[p['id'] for p in grid]
    W.require(ids==[c['id'] for c in prior]==mixed['component_ids'],
              'Use the full original rate prior at the same population indices.')
    groups=[k in active for k in ids]
    weights=[math.log(c['mass']) for c in prior]
    splits=[]
    # The derivative of the within-population off probability with respect
    # to log weight r is alpha_r * (I_off(r) - P_off). Its opposite applies
    # to active without a deposit. A deposit forces P_off exactly to zero.
    extra=[None]*len(grid)
    log_n=math.log(len(rows))
    for t,(row,mask) in enumerate(zip(rows,flags,strict=True)):
        logs=[p['population_rows'][t]['log_radon_nikodym'] for p in grid]
        high=max(v for v in logs if v is not None)
        terms=[None if v is None else (v-high)+w for v,w in zip(logs,weights,strict=True)]
        total=[None,None]
        for k,v in zip(groups,terms,strict=True):
            total[k]=paired._logadd(total[k],v)
        off,on=finite._binary_logs(*total)
        W.require(off is None or feature not in mask[-1],
                  'An inactive family cannot contribute a positive deposit in the original union.')
        splits.append((off,on))
        x=row['ln_normalized_numerator']
        if project and x is not None and off is not None and on is not None:
            for j,(k,v) in enumerate(zip(groups,terms,strict=True)):
                if v is not None:
                    z=math.fsum((logp,x,-log_n,off,on,v,-total[k]))
                    extra[j]=paired._logadd(extra[j],z)
    gradient={rid:(-1 if k else 1,z) for rid,k,z in zip(ids,groups,extra,strict=True) if z is not None}
    return splits,gradient


def _membership(feature,index,mask,split,t,conditional):
    """Log masses outside and inside the requested state for one population."""
    if split is None:
        if conditional:
            matched,other=PAIR_EVENTS[feature]
            if not matched.isdisjoint(mask[index]):
                return None,0.
            return (0.,None) if not other.isdisjoint(mask[index]) else (None,None)
        return (None,0.) if feature in mask[index] else (0.,None)
    off,on=split[t]
    if index<0:
        return on,off
    if conditional:
        # Compare a deposit with a positive rate and no deposit.
        return (None,on) if feature in mask[index] else (on,None)
    return (0.,None) if feature in mask[index] else (off,on)


def _probability(columns,index,feature,shared,projection,splits=None,conditional=False,spatial=None):
    """Integrate over locations, retaining the numerator and selection covariance."""
    # A_j and B_j are normalized original numerator and selection terms
    # with empirical mean one. q_j is the conditional feature probability.
    # For masses f (inside), g (outside), let d=f+g and D=sum p_j E_j[A d].
    # Both indicator masses can be fractional. With u=(1-q) f - q g the
    # influence is sum p_j [A u - B E_j[A u]] / D. Usually d=D=1.
    groups={}
    global_mass=[None,None]
    one_sided=[]
    support=[]
    for sid,logp,rows,flags in columns:
        n=len(rows)
        log_n=math.log(n)
        local=[None,None]
        split=splits[sid][0] if splits is not None else None
        # A resolved pair need not be present in every population.
        # Code 2 contributes to neither state, but still enters selection.
        membership=bytearray([2])*n if spatial is not None else None
        matched=positive=both=eligible=0
        for t,(row,mask) in enumerate(zip(rows,flags,strict=True)):
            x=row['ln_normalized_numerator']
            if x is not None:
                miss,hit=_membership(feature,index,mask,split,t,conditional)
                if membership is not None and (miss is not None or hit is not None):
                    membership[t]=int(hit is not None)
                positive+=1
                matched+=hit is not None
                both+=miss is not None and hit is not None
                eligible+=hit is not None or miss is not None
                local[0]=paired._logadd(local[0],_plus(x-log_n,miss))
                local[1]=paired._logadd(local[1],_plus(x-log_n,hit))
        support.append(dict(position_id=sid,positive_rows=positive,matching_rows=matched))
        if conditional:
            support[-1]['conditioning_rows']=eligible
        if split is not None:
            support[-1]['rows_supporting_both_sides']=both
        if not conditional:
            local=finite._binary_logs(*local)
        if spatial is not None:
            # Only keep membership on the complete union, without retaining
            # any other window masks or individual deposit records.
            spatial.append((logp,local,rows,membership))
        if None in local:
            one_sided.append(sid)
        for k in (0,1):
            global_mass[k]=paired._logadd(global_mass[k],_plus(logp,local[k]))
        groups.setdefault(None if shared else sid,[]).append((sid,logp,local,rows,flags))
    outside,inside=finite._binary_logs(*global_mass)
    # Condition after mixing the positions. Conditioning at each position
    # first would keep the wrong spatial weights when the source is active.
    log_mass=paired._logadd(*global_mass) if conditional else 0.
    metadata=dict(log_condition_probability=log_mass) if conditional else {}
    if None in global_mass:
        # No empirical variation anywhere. Do not allocate one zero
        # derivative per population and library mark for this pattern.
        return dict(probability=None if log_mass is None else (0. if inside is None else 1.),
                    log_probability=inside,log_complement=outside,
                    support_by_position=support,one_sided_position_ids=one_sided,
                    ln_standard_error=None,standard_error=None,**metadata)
    variance=None
    for group in groups.values():
        n=len(group[0][3])
        scale=math.log(n)+math.log(n-1)
        terms=[[] for _ in range(n)]
        for sid,logp,(miss,hit),rows,flags in group:
            sign,z=paired._difference(_plus(hit,outside),_plus(miss,inside))
            split,extra=splits[sid] if splits is not None else (None,{})
            if projection is not None:
                column=[]
                if conditional and extra:
                    # Only g depends on the split, with derivative -dP_off.
                    extra={key:(a,math.fsum((v,inside,-log_mass))) for key,(a,v) in extra.items()}
                projection[sid]=(column,extra,1 if index<0 or conditional else -1)
            for t,(row,mask) in enumerate(zip(rows,flags,strict=True)):
                no,yes=_membership(feature,index,mask,split,t,conditional)
                direction,delta=paired._difference(_plus(yes,outside),_plus(no,inside))
                a=_plus(row['ln_normalized_numerator'],delta)
                b=_plus(row['ln_normalized_denominator'],z)
                local=[]
                if a is not None:
                    local.append((direction,math.fsum((logp,a,-log_mass))))
                if b is not None:
                    local.append((-sign,math.fsum((logp,b,-log_mass))))
                terms[t].extend(local)
                if projection is not None:
                    column.append(paired._signed_sum(local))
        for items in terms:
            sign,z=paired._signed_sum(items)
            if sign:
                variance=paired._logadd(variance,2.*z-scale)
    logse=None if variance is None else variance/2.
    return dict(probability=0. if inside is None else math.exp(inside) or None,
                log_probability=inside,log_complement=outside,support_by_position=support,
                one_sided_position_ids=one_sided,ln_standard_error=logse,
                standard_error=None if logse is None else math.exp(logse) or None,**metadata)


def _location_errors(location,columns,field,shared,projections,feature):
    """Reweight the numerator by the original population's state, preserving selection."""
    outputs,fixed,gradients,refs=finite._spatial_gradients(location,field)
    primary=field=='log_probability'
    destination='numerical_integration' if primary else 'independent_error'
    sites=location['absent']['positions']
    size=len(sites)
    variances=[None]*len(outputs)
    library={}
    if primary and projections is not None:
        for k,(target,constant) in enumerate(zip(outputs,fixed,strict=True)):
            if constant:
                target['forward_library_error']=dict(status='constant_on_declared_support',standard_error=0.,ln_standard_error=None)
            else:
                library[k]={site['id']:([],{},1) for site in sites}
                projections[feature,k]=(target,library[k])
    for group in ([range(size)] if shared else ((i,) for i in range(size))):
        n=len(columns[group[0]][2])
        scale=math.log(n)+math.log(n-1)
        indices=(group[0],group[0]+size)
        local_gradients=gradients if shared else [{i:g[i] for i in indices if i in g} for g in gradients]
        for t in range(n):
            effects={}
            for i in group:
                _,local,rows,membership=columns[i]
                row=rows[t]
                for state in (0,1):
                    x=row['ln_normalized_numerator'] if state==membership[t] else None
                    effects[state*size+i]=paired._difference(None if x is None else x-local[state],
                                                            row['ln_normalized_denominator'])
                # Library marks can be shared even when the population
                # samples are disjoint. Keep both states at each site.
                for k,by_site in library.items():
                    terms=[]
                    for j in (i,i+size):
                        a,x=effects[j]
                        b,y=gradients[k].get(j,(0,None))
                        if a and b:
                            terms.append((a*b,x+y))
                    by_site[sites[i]['id']][0].append(paired._signed_sum(terms))
            if shared:
                effects={i:finite._signed_difference(v,effects[refs[i//size]+size*(i//size)])
                         for i,v in effects.items()}
            finite._accumulate_variance(variances,local_gradients,effects,None,scale)
    for target,constant,var in zip(outputs,fixed,variances,strict=True):
        status,se,z=finite._mean_error(constant,var)
        target[destination]=dict(status=status,standard_error=se,ln_standard_error=z)


def _unresolved_pair_bounds(features):
    """All unresolved Co ancestry can favor either pairing or neither."""
    for lane in ('primary','independent_check'):
        def mass(key):
            return features[key][lane]['log_probability']
        matched=paired._logadd(mass('same_parent_only'),mass('same_and_different_parents'))
        separate=mass('different_parents_only')
        unknown=mass('unknown_line_ancestry')
        row=features[COBALT_MATCH][lane]
        if matched is None and separate is None and unknown is None:
            row['ancestry_bounds']=None
            continue
        lower=finite._binary_logs(matched,paired._logadd(separate,unknown))[0]
        upper=finite._binary_logs(paired._logadd(matched,unknown),separate)[0]
        row['ancestry_log_bounds']=[lower,upper]
        row['ancestry_bounds']=[0. if z is None else math.exp(z) for z in (lower,upper)]


def summarize(observation,posterior,evidence,read,coupling,projections,*,include_deposits=True,readout_timing=False,
              rate_choices=None,designated=(),level=None):
    windows=studies.deposit_windows(observation)
    output=dict(kind=KIND,status='unavailable_position',scope=SCOPE,windows=[],streams={},
                numerical_coupling=coupling,original_trigger_ids=observation['selected_original_trigger_ids'])
    output['include_deposits']=include_deposits
    if include_deposits:
        output['scope']+=' Deposit counts use positive Ge steps from the first through the last sample of each window.'
    timing={}
    if readout_timing:
        output['scope']+=' Drift spans describe timing only. A nonzero mean outside all spans comes from the free-decay tails.'
        output['scope']+=' Mixed origins must share a trigger sample, even in the group view.'
        output['readout_timing']=dict(status='unavailable_position')
    if not posterior:
        return output
    if readout_timing:
        output['readout_timing'],timing=_timing_rows(observation,evidence,read,include_deposits)
        if timing:
            output['readout_timing']['voltage_products']=_voltage_products(
                observation,posterior,evidence,timing,coupling=='paired_by_population',projections,designated)
        if not timing and not include_deposits:
            output['status']='unavailable_saved_response'
            return output
    pair=_cobalt_pair(evidence) if include_deposits else None
    if pair:
        output['cobalt_line_pair']=pair
        if pair['status']!='saved_birth_windows':
            pair=None
    patterns=LINE_PATTERNS+(COBALT_MATCH,) if pair else ()
    if pair:
        pair['conditional_pair']=COBALT_MATCH
    mixed=tuple(output['readout_timing']['mixed_origins']) if timing else ()
    linked=bool(timing) and include_deposits
    if linked:
        triggers=[event['trigger_time_ns'] for event in observation['events']]
        if pair:
            pair['drifting_parents']=list(COBALT_DRIFT)
            pair['require_original_drift_group']=True
            patterns+=COBALT_DRIFT
        output['readout_timing'].update(drift_deposit_states=list(ANCHOR_STATES[:2]+DRIFT_DEPOSITS),
                                       trigger_times_ns=triggers)
        output['scope']+=' Drift and deposit matches use the same original occurrence from the first sample through the trigger sample inclusive.'
    origins={}
    family_patterns=family_group=()
    order=[]
    links=()
    families=evidence[0]['primary'][0]['source_families']
    rate_hits={}
    active_ids={}
    rate_features={}
    spatial={}
    if include_deposits and designated:
        patterns+=(DESIGNATED,DESIGNATED_DRIFT) if linked else (DESIGNATED,)
        output['designated_families']=list(designated)
        for f in families:
            if f['specification'].get('associated_cs_source_id',f['family_id']) in designated:
                rate_hits.setdefault((f['family_kind'],f['family_id']),[]).append(DESIGNATED)
    if include_deposits and rate_choices:
        for name,model in rate_choices.items():
            if 'isotope_id' not in model and 'photon_family_id' not in model and 'parent_family_id' not in model:
                continue
            owners={f['family_id'] for f in families if f['family_kind']=='new_parent'
                    and (f['source_id']==model.get('isotope_id') or f['family_id'] in
                         (model.get('photon_family_id'),model.get('parent_family_id')))}
            feature='deposit_'+name
            no_hit='active_no_deposit_'+name
            given='deposit_given_active_'+name
            patterns+=(feature,no_hit,given)
            rate_features[no_hit]=feature,False
            rate_features[given]=feature,True
            for f in families:
                owner=f['specification'].get('associated_cs_source_id',f['family_id'])
                if owner in owners:
                    rate_hits.setdefault((f['family_kind'],f['family_id']),[]).append(feature)
            active=model['vectors'][1]
            active_ids[feature]=set(active['component_ids'])
            output.setdefault('rate_deposits',[]).append(dict(
                studies._pick(model,('isotope_id','photon_family_id','energy_keV','parent_family_id','parent_isotope')),feature=feature,
                inactive={},active_without_deposit=no_hit,deposit_given_active=given,
                positive_rate_probability=active['probability'],
                independent_positive_rate_log_probability=active['independent_log_probability']))
    if include_deposits and any(f['source_id']==CESIUM for f in families):
        order=_disjoint_order(windows)
        stock=any(f['family_kind']=='initial_inventory' for f in families)
        cs=CESIUM_FEATURES+(('initial_inventory','new_and_initial_barium') if stock else ())
        patterns+=cs
        if order:
            links=CESIUM_LINKS+(('cs_then_initial_barium',) if stock else ())
        output['cesium']=dict(source_id=CESIUM,patterns=list(cs),ordered_links=list(links),
                              later_trigger_ids=[observation['events'][i]['original_trigger_id'] for i,_ in order])
        if links:
            output['cesium']['conditional_pair']=CESIUM_MATCH
            links+=(CESIUM_MATCH,)
    if include_deposits and len(families)>1:
        roster=studies.deposit_families(families)
        output['deposit_families']=roster
        origins={(r['family_kind'],r['family_id']):r for r in roster}
        family_patterns=('multiple_deposit_families',*(r[k] for r in roster for k in ('alone','shared')))
        family_group=('no_deposit',*family_patterns,*(r['all_windows'] for r in roster))
    windows_out=[dict(original_trigger_id=event['original_trigger_id'],sample_span_ns=[lo,hi],features={})
                 for event,(lo,hi) in zip(observation['events'],windows,strict=True)]
    features=(FEATURES+family_patterns+patterns if include_deposits else ())+(TIMING+mixed if timing else ())
    if linked:
        features+=DRIFT_DEPOSITS+(DISJOINT,)
    blocks=[(row,features) for row in windows_out]
    for i,_ in order:
        blocks[i]=(windows_out[i],features+links)
    if len(windows)>1:
        names=GROUP_FEATURES
        ordered=sorted(windows)
        if any(a[1]>=b[0] for a,b in zip(ordered,ordered[1:])):
            names+=('shared_step_in_overlapping_windows',)
        if min(hi for lo,hi in windows)<max(lo for lo,hi in windows):
            names+=('one_history_in_disjoint_windows',)
        output['group']=dict(original_trigger_ids=observation['selected_original_trigger_ids'],features={})
        features=(names+family_group+patterns+links if include_deposits else ())+(GROUP_TIMING+mixed if timing else ())
        if linked:
            features+=(DISJOINT,)
        blocks.append((output['group'],features))
    cache={}
    optional=output.get('rate_deposits',[])
    energies={}
    for lane,field in (('primary','log_probability'),('independent_check','independent_log_probability')):
        columns=[]
        energy_columns=[]
        splits={feature:{} for feature in active_ids}
        project=lane=='primary' and projections is not None
        for index,(point,source) in enumerate(zip(posterior,evidence,strict=True)):
            profile,mixed,moment,streams,libraries=source[lane]
            rows=moment['rows']
            W.require(moment['population_count']==len(streams['rows'])==len(rows)>1 and
                      [r['row_ordinal'] for r in rows]==list(range(len(rows))) and not moment['unknown_population_ids'],
                      'Retain all original populations and their normalized lane terms.')
            spans=timing.pop((lane,index),None)
            flags=[entry[0] for entry in spans] if spans else None
            if include_deposits:
                tables=_marks(profile,libraries,read,cache,pair)
                deposits,steps=zip(*(_features(read(r['population_roster'])[1],read,tables,windows,pair,origins,order,rate_hits,
                                               drift=spans[t][1] if linked else None,triggers=triggers if linked else None)
                                    for t,r in enumerate(streams['rows'])),strict=True)
                energy_columns.append((point['id'],point[field],rows,steps))
                if flags is not None:
                    for pop,extra in zip(deposits,flags,strict=True):
                        for event,patterns_at_sample in zip(pop,extra,strict=True):
                            event.update(patterns_at_sample)
                flags=deposits
                for feature,active in active_ids.items():
                    splits[feature][point['id']]=_rate_split(profile,mixed,rows,flags,point[field],feature,active,project)
            columns.append((point['id'],point[field],rows,flags))
        if energy_columns:
            energies[lane]=_population_stream(energy_columns)
        output['streams'][lane]=[dict(position_id=sid,population_count=len(rows)) for sid,_,rows,_ in columns]
        def store(i,name,destination):
            projection={} if project else None
            feature,conditional=rate_features.get(name,(name,name in PAIR_EVENTS))
            split=splits[feature] if i<0 or name in rate_features else None
            locations=None
            if (len(posterior)>1 and i==len(blocks)-1 and
                    (name in (DESIGNATED,DESIGNATED_DRIFT) or name in PAIR_EVENTS)):
                locations=spatial.setdefault(name,{}).setdefault(field,[])
            value=_probability(columns,i,feature,coupling=='paired_by_population',projection,split,conditional,locations)
            if projection:
                projections[i,name]=(value,projection)
            elif projection is not None:
                value['forward_library_error']=dict(status='unavailable_condition' if value.get('log_condition_probability',0.) is None
                                                    else 'unavailable_zero_empirical_variance',
                                                    standard_error=None,ln_standard_error=None)
            destination[lane]=value
        # A zero rate applies to the entire acquisition. Store it only once.
        for item in optional:
            store(-1,item['feature'],item['inactive'])
        for i,(window,names) in enumerate(blocks):
            for feature in names:
                store(i,feature,window['features'].setdefault(feature,{}))
    if pair:
        for window,_ in blocks:
            _unresolved_pair_bounds(window['features'])
    for results in ([item['inactive'] for item in optional],*(w['features'].values() for w,_ in blocks)):
        for result in results:
            first,second=result['primary'],result['independent_check']
            a,b=first['standard_error'],second['standard_error']
            if any(v.get('log_condition_probability',0.) is None for v in (first,second)):
                result['status']='unavailable_condition'
            elif first['one_sided_position_ids'] or second['one_sided_position_ids']:
                result['status']='one_sided_numerical_support'
            elif not a or not b or first['probability'] is None or second['probability'] is None:
                result['status']='unavailable_numerical_precision'
            elif abs(first['probability']-second['probability'])>2.*math.hypot(a,b):
                result['status']='numerical_disagreement'
            else:
                result['status']='conditional_empirical_only'
    if energies:
        shared=coupling=='paired_by_population'
        for i,(block,_) in enumerate(blocks):
            measures=[]
            def measure(key):
                return _measure(energies,lambda steps:steps[i].get(key,0.),shared,projections,('energy',i,key),'keV')
            for f in families:
                key=f['family_id']
                result=dict(family_id=key,family_kind=f['family_kind'],source_id=f['source_id'],**measure(key))
                if f['source_id']==CESIUM or (pair and f['source_id']==COBALT):
                    names=CESIUM_ENERGY if f['source_id']==CESIUM else COBALT_ENERGY
                    result['branches']={name:measure((key,name)) for name in names}
                if f['family_kind']=='initial_inventory':
                    result['associated_cs_source_id']=f['specification']['associated_cs_source_id']
                measures.append(result)
            if len(families)>1:
                def complete(steps):
                    return math.fsum(steps[i].get(f['family_id'],0.) for f in families)
                total=_measure(energies,complete,shared,projections,('energy',i,None),'keV')
                measures.append(dict(family_id=None,family_kind='total',**total))
            block['deposited_energy']=measures
    for name,lanes in spatial.items():
        status=blocks[-1][0]['features'][name]['status']
        location=finite._conditional_positions(posterior,lanes,level,status,'conditional_on_'+name)
        if 'present_minus_absent' in location:
            for field,columns in lanes.items():
                _location_errors(location,columns,field,coupling=='paired_by_population',projections,name)
        section='pair_locations' if name in PAIR_EVENTS else 'designated_locations'
        output.setdefault(section,{})[name]=location
    output.update(status='saved_history_diagnostic_only',windows=windows_out)
    return output
