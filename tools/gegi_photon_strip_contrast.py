"""Evaluate a fixed spatial contrast on the archived monoenergetic readout."""
import argparse
from contextlib import closing
import math
from pathlib import Path
import sqlite3

from gegi_event_store import Store
from gegi_guided_cobalt import W, bind, bound, save

KIND = 'gegi_photon_strip_contrast_v1'


def strip_weights(sensitivity, energy):
    marginals = []
    for side in (-1, 1):
        key, = [k for k,p in sensitivity['positions_mm'].items() if p == [40*side,0,40]]
        row, = [r for r in sensitivity['rows'][key] if r['energy_keV'] == energy]
        marginals.append([math.fsum(col)/row['total'] for col in row['cells'][1:-1]])
    # Pool the two spatially unresolved edges into a neutral guard mark.
    return [(r-l)/(r+l) for l,r in zip(*marginals, strict=True)]+[0.]


def score(contacts, weights):
    """One bounded value per accepted reading. No site order or truth input."""
    x = sorted({c for c in contacts if 1 <= c <= 17})
    W.require(x, 'Accepted reading without any collecting X channel.')
    return math.fsum(weights[i-1] for i in x)/len(x)


def estimate(values, missing, emitted):
    total = math.fsum(values)
    bounds = [(total-missing)/emitted, (total+missing)/emitted]
    return dict(sum=total, per_emitted=total/emitted, completion=bounds,
                decision='left' if bounds[1]<0 else 'right' if bounds[0]>0 else 'unresolved')


def block_result(item, weights):
    path = bound(item)
    receipt = W.read(path)
    ident = receipt['identity']
    batch = ident['batch']
    ref = dict(ref=(path.parent/'events.sqlite').relative_to(W.ROOT).as_posix(),
               sha256=receipt['artifacts']['events.sqlite']['sha256'])
    dbfile = bound(ref)
    scores, missing, rejected = [], [], []
    with closing(sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True)) as db:
        store = object.__new__(Store)
        store.db, store.path = db, dbfile
        W.require(db.execute('SELECT 1 FROM completion').fetchone(), 'Incomplete archived readout.')
        for primary, group in store.keys():
            event, _ = store.read(primary, group)
            W.require(group == event['group_id'] == 0 and primary == event['initial_primary_id']
                      and 0 <= primary < batch['primary_count'] and event['chunk_index'] == ident['chunk_index']
                      and event['source_id'] == 'gegi_mono_gamma_v1', 'Keep the original single group per photon.')
            status = event['status']
            if status in ('native_failed','step_limit','stopped_without_contact'):
                missing.append([primary,status])
                continue
            W.require(status == 'completed', 'Unknown archived drift status.')
            measured = event['readout_summary']
            if not measured['accepted']:
                rejected.append([primary,measured['reason']])
                continue
            contacts = measured['significant_collecting_channel_ids']
            scores.append([primary,score(contacts, weights)])
    n = batch['primary_count']
    stats = estimate((s for _,s in scores), len(missing), n)
    return dict(receipt=item, store=ref, chunk=ident['chunk_index'], offset=ident['campaign_initial_offset'],
                emitted=n, scores=scores, missing=missing, rejected=rejected,
                zero=n-len(scores)-len(missing)-len(rejected), **stats)


def run(declaration, folder):
    cfg = W.read(bound(declaration))
    for item in cfg['inputs']:
        bound(item)
    sensitivity = W.read(bound(cfg['first_interaction_map']))
    inputs = W.read(bound(sensitivity['declaration']))
    campaign = W.read(bound(inputs['campaign']))
    W.require(cfg['kind']==KIND+'_declaration' and sensitivity['kind']=='gegi_first_interaction_map_v1'
              and cfg['energy_keV']==662., 'Use the bound 662 keV maps and historical readout.')
    weights = strip_weights(sensitivity, cfg['energy_keV'])
    folder.mkdir(exist_ok=True, parents=True)
    summaries, parts = [], []
    for group, items in inputs['archive'].items():
        rows = []
        for item in items:
            receipt = W.read(bound(item))
            ident = receipt['identity']
            W.require(ident['source_group']==group and campaign['chunks'][str(ident['chunk_index'])]==item['sha256'],
                      'Use each original monoenergetic exposure once.')
            path = folder/f"chunk-{ident['chunk_index']:04d}.json"
            if not path.exists():
                save(path, dict(declaration=declaration, producer=bind(Path(__file__)),
                                **block_result(item, weights)))
            row = W.read(path)
            W.require(row['declaration']==declaration and row['receipt']==item, 'Mismatched contrast checkpoint.')
            rows.append(row)
            parts.append(bind(path))
        accepted = sum(len(r['scores']) for r in rows)
        missing = sum(len(r['missing']) for r in rows)
        rejected = sum(len(r['rejected']) for r in rows)
        emitted = sum(r['emitted'] for r in rows)
        zero = sum(r['zero'] for r in rows)
        saved = campaign['groups'][group]
        W.require(emitted == saved['initial_primaries'] and zero == saved['zero_deposit_primaries']
                  and accepted == saved['readout_accepted_groups']
                  and missing == saved['native_failed_groups']+saved['native_flagged_groups']
                  and missing+rejected == saved['readout_rejected_groups'],
                  'Close the historical signal ledger including all failures and rejected readings.')
        stats = estimate((r['sum'] for r in rows), missing, emitted)
        # Reveal the configured side only for reporting.
        point, = [r['key'] for r in sensitivity['comparison'] if r['group']==group]
        side = 'left' if sensitivity['positions_mm'][point][0] < 0 else 'right'
        summaries.append(dict(key=point, configured=side, emitted=emitted, zero=zero, accepted=accepted,
                              missing=missing, rejected=rejected, batches=len(rows),
                              correct=sum(r['decision']==side for r in rows),
                              unresolved=sum(r['decision']=='unresolved' for r in rows), **stats))
        print(summaries[-1], flush=True)
    save(folder/'COMPLETE.json',dict(kind=KIND, status='completed', producer=bind(Path(__file__)),
         declaration=declaration, first_interaction_map=cfg['first_interaction_map'], weights=weights,
         parts=parts, summary=summaries, scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()), args.output.resolve())
