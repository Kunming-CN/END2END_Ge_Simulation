"""Calibrate a local continuous response with full-duration simulated acquisitions."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np

import gegi_continuous_source_clock as clocks
from gegi_marked_pose_range import side
from gegi_pose_range_response import W, bind, bound, read, save

KIND = 'gegi_stream_mark_calibration_v1'


def marks(cards):
    """Collecting contacts on continuous cards differ from isolated step contacts."""
    rows = []
    for card in cards:
        guards = card['guard_contact_ids']
        ids = set(guards+card['x_collecting_strips']+card['y_collecting_strips'])
        flags = card['event_energy_flags']
        W.require(all(1<=c<=34 for c in ids),'Use the detector contact numbering.')
        rows.append(dict(mask=sum(1<<(c-1) for c in ids),energy_keV=card['energy_keV'],
                         guard=bool(guards or 'guard_collection' in flags),energy_flags=flags))
    return rows


def sample(clock, key, point, index, part, reference, changed=False):
    view = clock['views'][key]
    schedule = read(part['schedule'])
    trace = read(reference)
    stats = trace['readout']
    W.require(trace['schedule']==part['schedule'] and trace['point'] in (point,None)
              and schedule['view']==key and schedule['replicate']==index
              and stats['status']=='completed' and stats['producer_sha256']==clocks.stream.PRODUCER_SHA256
              and stats['sample_frames_processed']==view['observation']['frames']
              and stats['accepted_trigger_count']==len(trace['cards']),
              'Require the paired background, complete electronics clock and every accepted card.')
    pulses = trace['added'] if changed else schedule['cobalt'][point]
    return dict(view=key,pose=view['pose'],point=point,replicate=index,schedule=part['schedule'],
                record=reference,co=len(pulses),ba=len(schedule['background']),marks=marks(trace['cards']))


def prepare(declaration, folder):
    cfg = read(declaration)
    for ref in cfg['inputs']:
        bound(ref)
    arrivals = read(cfg['arrivals'])
    batch = read(arrivals['reference'])
    clock = read(batch['clock'])
    response = read(cfg['response'])
    matrix = read(clock['matrix'])
    law = read(clock['declaration'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['reference']==arrivals['reference']
              and response['matrix']==clock['matrix'] and batch['replicates']==arrivals['replicates']
              and matrix['positions_mm']==clock['positions_mm'],'Keep the same source transforms and paired simulations.')
    edits = {(u['view'],u['point']):u for u in arrivals['pending']}
    pending,rows,opened = [],[],[]
    for key,v in clock['views'].items():
        obs = v['observation']
        if obs['open']:
            opened.append(dict(view=key,watermark_ns=obs['watermark_ns'],frames=obs['frames']))
            continue
        W.require(obs['watermark_ns']==clock['live_ns'] and len(batch['parts'][key])==batch['replicates'],
                  'Use only the common complete exposure, including its tail.')
        for i,part in enumerate(batch['parts'][key]):
            for point,ref in part['recordings'].items():
                edit = edits.get((key,point))
                if edit and edit['rows'][i]['deposits']:
                    W.require(edit['rows'][i]['schedule']==part['schedule'],'Keep the scheduled Co additions.')
                    pending.append(dict(view=key,point=point,replicate=i))
                else:
                    rows.append(sample(clock,key,point,i,part,ref))
    # For the independent target all background donors can contribute.
    background = []
    for j in range(3):
        names = [c['views'][j] for c in matrix['cases']]
        bank = dict(n=sum(clock['ba'][k]['n'] for k in names),
                    marks=[r for k in names for r in clock['ba'][k]['marks']])
        rate = clocks.schedule(bank,clock['exposure_ns'],clock['live_ns'],
                               law['ba_initial_per_s'],law['lambda_per_ns'])
        background.append(dict(donors=names,n=bank['n'],known=rate['known'],unavailable=rate['unavailable']))
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'prepared.json',dict(kind=KIND+'_prepared',declaration=declaration,producer=bind(Path(__file__)),
         clock=batch['clock'],rows=rows,pending=pending,open_views=opened,background=background,
         scale_keV=sum(matrix['line']['window_keV'])/2,co_Bq=law['co_Bq'],ba_initial_per_s=law['ba_initial_per_s']))
    print('Closed references ready',len(rows),'pending',len(pending),'accepted cards',sum(len(r['marks']) for r in rows))


def assemble(prepared, weighted, folder):
    data = read(prepared)
    cfg = read(data['declaration'])
    for ref in cfg['inputs']:
        bound(ref)
    ensemble = read(weighted)
    clock = read(ensemble['clock'])
    response = read(cfg['response'])
    W.require(data['kind']==KIND+'_prepared' and data['producer']==bind(Path(__file__))
              and ensemble['original']==cfg['reference'] and ensemble['arrivals']==cfg['arrivals']
              and clock['base_clock']==data['clock'] and clock['matrix']==response['matrix'],
              'Complete only the pending inputs in the same reference ensemble.')
    rows = data['rows']
    for r in rows:
        part = ensemble['parts'][r['view']][r['replicate']]
        W.require(part['recordings'][r['point']]==r['record'],'Preserve all unaffected traces.')
    changed = {(u['view'],u['point'],i) for u in ensemble['updates'] for i in u['changed']}
    for r in data['pending']:
        key,point,i = r['view'],r['point'],r['replicate']
        part = ensemble['parts'][key][i]
        rows.append(sample(clock,key,point,i,part,part['recordings'][point],(key,point,i) in changed))
    expected = {(k,point,i) for k,v in clock['views'].items() if not v['observation']['open']
                for point in clock['positions_mm'] for i in range(ensemble['replicates'])}
    W.require(len(rows)==len(expected) and {(r['view'],r['point'],r['replicate']) for r in rows}==expected,
              'Use all complete views, including unchanged empty Co traces.')
    sources = read(clock['matrix'])
    positions = sources['positions_mm'] | sources['local_positions_mm']
    poses = []
    for j,bg in enumerate(data['background']):
        group = [r for r in rows if r['pose']==j]
        cells = {k:v for k,v in clock['views'].items() if v['pose']==j and not v['observation']['open']}
        endpoint = {}
        for key in clock['positions_mm']:
            bank = sources['roster'][key][j]
            laws = [v['cobalt'][key] for v in cells.values()]
            W.require(all(t['bank']==bank and t['known']==laws[0]['known'] and
                          t['unavailable']==laws[0]['unavailable'] for t in laws),
                      'Preserve the same complete current bank at each endpoint.')
            endpoint[key] = dict(side=side(positions[bank][0]),known=laws[0]['known'],
                                 unavailable=laws[0]['unavailable'])
        signs = sorted({v['side'] for v in endpoint.values()})
        design = []
        support = defaultdict(list)
        for r in group:
            sign = endpoint[r['point']]['side']
            design.append([1,r['ba'],*[r['co'] if s==sign else 0 for s in signs]])
            support[sign].append([r['co'],r['ba']])
        x = np.asarray(design,float)
        W.require(np.linalg.matrix_rank(x)==x.shape[1],'The complete reference counts cannot identify every slope.')
        poses.append(dict(rows=group,signs=signs,design=design,inverse=np.linalg.pinv(x).tolist(),
                          support=dict(support),endpoint=endpoint,background=bg))
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,prepared=prepared,weighted=weighted,clock=ensemble['clock'],
         response=cfg['response'],producer=bind(Path(__file__)),poses=poses,co_Bq=data['co_Bq'],
         ba_initial_per_s=data['ba_initial_per_s'],scale_keV=data['scale_keV'],live_ns=clock['live_ns'],
         exposure_ns=clock['exposure_ns'],scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--declaration',type=Path)
    mode.add_argument('--prepared',type=Path)
    parser.add_argument('--weighted',type=Path)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep continuous reference traces local.')
    if args.declaration:
        prepare(bind(args.declaration),dest)
    else:
        W.require(args.weighted,'Supply the completed weighted references.')
        assemble(bind(args.prepared),bind(args.weighted),dest)
