"""First Ge deposit from each new Cs-137 family on a finite three-view clock."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_isolated_line_response import W,bind,read,save

KIND = 'gegi_cs_delay_response_v1'


def summarize(blocks,exposure,live,alpha):
    """One admission per whole parent, averaged over its uniform birth time."""
    from scipy.special import betaincinv
    n = positive = groups = 0
    early = []
    for part in blocks:
        n += part['parents']
        positive += len(part['positive'])
        seen = set()
        for row in part['positive']:
            i = row['local_id']
            W.require(0<=i<part['parents'] and i not in seen,'Count each physical parent once.')
            seen.add(i)
            delays = row['delays_ns']
            groups += len(delays)
            first = min(delays)
            W.require(first>=0,'Keep original parent-relative onset times.')
            if first<live:
                early.append(min(exposure,live-first)/exposure)
    # A family with any possible in-window deposit bounds the probability
    # integrated over birth times. The bound is valid for partial overlaps too.
    k = len(early)
    upper = float(betaincinv(k+1,n-k,1-alpha)) if k<n else 1.
    return dict(parents=n,positive=positive,zero=n-positive,groups=groups,early=k,
                probability=math.fsum(early)/n,upper=upper)


def project(model,activity_Bq):
    """Independent Poisson births across the three fixed exposures."""
    W.require(0<=activity_Bq<math.inf,'Use a finite nonnegative Cs activity in Bq.')
    births = activity_Bq*(model['exposure_ns']*1e-9)
    def chance(p,u):
        return dict(mean_families=births*p,probability=-math.expm1(-births*p),
                    upper=-math.expm1(-births*u))
    rows = model['views']
    views = [dict(source_mm=row['source_mm'],parents=row['parents'],early=row['early'],
                  **chance(row['probability'],row['upper'])) for row in rows]
    joint = chance(math.fsum(r['probability'] for r in rows),math.fsum(r['upper'] for r in rows))
    return dict(births_per_view=births,confidence=model['confidence'],views=views,combined=joint)


def native_batch(bank):
    """One native store for B− and B+. Preserve the individual block and parent IDs."""
    cfg = read(bank['declaration'])
    archive = read(bank['archive'])
    reference = read(archive['reference'])
    geometry = reference['provenance']['transport_inputs']['geometry.gdml']
    parents = []
    census = {}
    offset = 0
    for ref,case in zip(bank['blocks'],cfg['cases'],strict=True):
        block = read(ref)
        meta = read(block['prepared'])
        key = case['id']
        W.require(block['declaration']==bank['declaration'] and block['case']==case and key not in census
                  and meta['source_id']==reference['source_id'] and meta['source_position_global_mm']==case['source_mm']
                  and meta['files_sha256']['geometry.gdml']==geometry['sha256']
                  and meta['coordinate_transform']==reference['coordinate_transform']
                  and meta['seed']==case['seed'] and block['parents']==case['parents'],
                  'Bind the original Cs transport and native coordinates for each detector frame.')
        count = dict(pose=case['pose'],parents=case['parents'],positive=len(block['positive']),early=0)
        census[key] = count
        for r in block['positive']:
            if min(r['delays_ns'])>=cfg['live_ns']:
                continue
            event = r['event']
            local = r['local_id']
            W.require(event['event_id']==local and event['vertex']['time']==0.
                      and [g['origin_time_ns'] for g in event['pulse_groups']]==r['delays_ns'],
                      'Keep the original relative deposit times.')
            event.update(transport_event_id=local,event_id=offset+local)
            steps = {s['raw_row_index']:s for s in event['steps']}
            groups = [dict(original_group_id=g['group_id'],onset_from_parent_ns=g['origin_time_ns'],
                           expected_transport_steps=[steps[i] for i in g['row_indices']]) for g in event['pulse_groups']]
            count['early'] += sum(t<cfg['live_ns'] for t in r['delays_ns'])
            parents.append(dict(parent_id=event['event_id'],source_parent_identity=[key,local],
                                source_id=event['source_id'],parent_origin_absolute_ns=0.,transport_event=event,
                                native_groups=groups,deposition_status='nonzero_deposit'))
        offset += case['parents']
    return dict(initial_parent_count=offset,parents=parents,live_time_ns=cfg['live_ns'],
                census=dict(blocks=census,early=sum(v['early'] for v in census.values()))),reference


def build(source):
    bank = read(source)
    cfg = read(bank['declaration'])
    inventory = read(cfg['inventory'])
    held = read(read(inventory['prior'])['schedule'])
    archive = read(cfg['archive'])
    template = read(cfg['template'])
    exposure,live = cfg['exposure_ns'],cfg['live_ns']
    poses = cfg['positions_mm']
    W.require(bank['kind']=='gegi_cs_delay_bank_v1' and bank['archive']==cfg['archive']
              and read(archive['reference'])['provenance']['transport_inputs']['prepared.json']==cfg['template']
              and template['source_position_global_mm']==poses[0] and 0<exposure<=live<=archive['live_time_ns']
              and live==inventory['live_time_ns'] and read(inventory['schedule'])['exposure_ns']==exposure
              and len(poses)==3 and all(r['source_mm']==poses[r['pose']] for r in held['exposures']),
              'Use the actual detector frames and birth window for all three positions.')
    inputs = [[],[],[]]
    seeds = {r['seed'] for r in held['exposures']}
    def admit(j,item,seed):
        W.require(seed not in seeds,'Keep calibration and observed histories separate.')
        seeds.add(seed)
        inputs[j].append(item)
    for ref in archive['blocks']:
        block = read(ref)
        admit(0,block,read(block['original'])['identity']['batch']['radiation_seed'])
    for ref,case in zip(bank['blocks'],cfg['cases'],strict=True):
        block = read(ref)
        j = case['pose']
        W.require(j in (1,2) and block['case']==case and block['declaration']==bank['declaration']
                  and block['parents']==case['parents'] and case['source_mm']==poses[j],
                  'Keep each independent bank in its own detector frame.')
        admit(j,block,case['seed'])
    confidence = cfg['confidence']
    views = [dict(source_mm=pos,**summarize(parts,exposure,live,(1-confidence)/3))
             for pos,parts in zip(poses,inputs,strict=True)]
    W.require(all(views[0][k]==archive['census'][k] for k in ('parents','positive','groups')),
              'Reuse all archived Cs parents at the matching position.')
    model = dict(kind=KIND,producer=bind(Path(__file__)),bank=source,inventory=cfg['inventory'],
                 exposure_ns=exposure,live_ns=live,confidence=confidence,views=views,
                 scope='Ge deposit from a new family anywhere in the planned window. '
                       'One-sided simultaneous upper bounds use independent transport parents. '
                       'A deposit need not change any accepted trigger.')
    return dict(model,reference_Bq=cfg['cs_Bq'],reference=project(model,cfg['cs_Bq']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local') and not target.exists(),'Preserve saved delay responses.')
    result = build(bind(args.bank))
    save(target,result)
    print(result['reference'])
