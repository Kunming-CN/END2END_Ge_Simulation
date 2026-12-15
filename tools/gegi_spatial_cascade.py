"""Join already frozen spatial comparisons to the two-line deposit ledger, calibration only."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_spatial_inputs import W, bind, bound, read, save

KIND = 'gegi_spatial_cascade_v1'


def labels(study):
    """A repeated detector column has the same comparable parents under endpoint reversal."""
    columns = {}
    for view in study['views']:
        for p in view['projections'][:2]:
            identified = {(r['component'],r['block'],r['parent']):r['mass'] for r in p['rows']}
            W.require(len(identified)==len(p['rows']) and identified==columns.setdefault(p['column'],identified),
                      'Compare only the same measured parents at reused detector locations.')
    return columns


def summarize(column,available,unknown):
    groups = {}
    for name,selection in [('triggers',available),('comparable',column)]:
        both = [key for key in selection if available[key][1]]
        mass = math.fsum(available[key][0] for key in selection)
        joint = math.fsum(available[key][0] for key in both)
        W.require(mass>0 and joint<=mass,'Preserve the measured total.')
        groups[name] = dict(count=len(selection),mass=mass,both=len(both),both_mass=joint,
                            fraction=joint/mass)
    W.require(all(available[key][0]==weight for key,weight in column.items()),'Keep each original weight.')
    return dict(groups=groups,unknown_mass=unknown,
                rows=[dict(component=c,block=b,parent=i,mass=w,both=available[c,b,i][1])
                      for (c,b,i),w in column.items()])


def build(declaration):
    cfg = read(declaration)
    for ref in cfg['software']:
        bound(ref)
    study = read(cfg['parallax'])
    original = read(study['declaration'])
    archive = read(original['archive'])
    sites = read(original['sites'])
    source = read(read(sites['declaration'])['measurements'])
    response = read(read(source['declaration'])['response'])
    rest = read(read(response['declaration'])['complement'])
    support = read(read(rest['declaration'])['support'])
    paired = read(support['paired'])
    match = read(paired['declaration'])
    full = read(match['archive'])
    contact = read(match['contact_archive'])
    chosen = labels(study)
    W.require(cfg['kind']==KIND+'_declaration' and study['kind']=='gegi_spatial_parallax_v1'
              and chosen.keys()==set(source['columns'])|{archive['key']}
              and read(full['declaration'])['archive']==match['contact_archive']
              and read(archive['declaration'])['marks']==contact['marks']
              and archive['denominator']==full['support']['parents']==paired['archive']['parents'],
              'Match the archived decays, joint energy records and sealed spatial responses.')
    output = {}
    for key,ref in source['columns'].items():
        items = read(ref)
        direct = support['columns'][key]['positive']
        guided = {r['parent']:r for r in paired['ledgers'][key]['positive']}
        available = {}
        for component in ('direct','complement'):
            for r in items[component]['positive']:
                if r['status']!='triggered':
                    continue
                i = r['parent']
                if component=='direct':
                    truth = direct[str(i)]
                else:
                    truth = guided[i]
                    W.require(truth['measured']==r['original'] and truth['outcome']==r['status']
                              and truth['mass']==r['mass'],'Join the exact guided parent.')
                available[component,None,i] = (r['mass'],truth['category']=='both')
        summary = response['summary'][key]
        record = summarize(chosen[key],available,summary['total_missing'])
        triggers = record['groups']['triggers']
        W.require(triggers['count']==items['counts']['triggered']
                  and math.isclose(triggers['mass'],summary['total_mass']),'Keep all weighted triggers.')
        output[key] = record
    key = archive['key']
    n = archive['denominator']
    available = {}
    for part,block in zip(read(contact['marks'])['parts'],full['blocks'],strict=True):
        both = {row['parent']:row['isolated'] for row in block['rows']}
        for r in read(part)['rows']:
            i = r['id']
            W.require(r['block']==block['index'],'Keep block-local archive identities.')
            if i in both:
                W.require((both[i]=='unknown')==(r['triggered'] is None),'Keep unresolved two-line parents.')
            if r['triggered']:
                available['archive',r['block'],i] = (1/n,i in both)
    output[key] = summarize(chosen[key],available,archive['counts']['unknown']/n)
    totals = output[key]['groups']['triggers']
    W.require(totals['count']==paired['archive']['triggers'] and totals['both']==paired['archive']['counts']['triggered'],
              'Retain the original two-line and first-trigger totals.')
    return dict(kind=KIND,declaration=declaration,producer=bind(Path(__file__)),columns=output,scope=cfg['scope'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    target = path.parent/'COMPLETE.json'
    W.require(path.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the original cascade join.')
    out = build(bind(path))
    save(target,out)
    for key,c in out['columns'].items():
        print(key,c['groups']['comparable'])
