"""Capture three continuous Co and Ba views with signed ADC windows on the same stream."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from pathlib import Path

import gegi_interior_stream as stream
import gegi_spatial_stream as spatial
from gegi_interior_stream import W, bind, mixed, read, save

model = mixed.model
CARD = ('trigger_time_ns','rise_end_ns','x_collecting_strips','y_collecting_strips',
        'guard_contact_ids','x_sum_keV','y_sum_keV','energy_keV','flags','event_energy_flags')


def record(items,store,layout,live,noise_seed):
    """A single digitizer supplies the conventional trigger cards and all measured windows."""
    cards = []
    def observe(event,context):
        if context['readout_rejection_reason'] is None:
            card = model.dual._trigger_card(event,windows.neighbors,geometry=layout)
            cards.append(dict(id=context['readout_trigger_id'],candidate=bool(model.selection.candidate_decision(card)[0]),
                              **{k:card[k] for k in CARD}))
    windows = spatial.Windows(layout,observe=observe)
    adc = model.stream.StreamingReadout(noise_seed=noise_seed,on_readout_context=windows)
    ordered = sorted(items,key=lambda item:item[0])
    missing = [dict(onset_ns=t,parent=r['source_parent_identity'],group=r['original_group_id'],status=r['native_status'])
               for t,r in ordered if t<live and not r['native_qualified']]
    stop = missing[0]['onset_ns'] if missing else live
    used = 0
    for onset,row in ordered:
        if onset>=stop:
            break
        event,signals = store.read(row['event_id'],row['group_id'],with_signals=True)
        W.require(signals is not None and row['input_sha256']==event['input_event_sha256']
                  and row['source_parent_identity']==event['input_group']['source_parent_identity']
                  and model.pulse.D.terminal_contacts_complete(event),'Use the scheduled qualified parent current.')
        adc.advance(onset)
        adc.push(model.pulse.prepare_native(signals,layout,terminal_complete=True),onset)
        used += 1
    stats = adc.advance(stop) if missing else adc.finalize(live)
    checkpoint = adc.checkpoint() if missing else None
    snapshot = windows.snapshot(stats,checkpoint)
    return dict(status=stats['status'],committed=len(cards),count=None if missing else len(cards),
                readout=stats,cards=cards,groups_used=used,groups_after_window=sum(t>=live for t,_ in ordered),
                missing=missing,checkpoint=checkpoint,spatial=snapshot)


def verify(rec):
    """Check a saved view without regenerating any samples."""
    capture,stats = rec['spatial'],rec['readout']
    rows = capture['rows']
    accepted = [r for r in rows if r['rejection'] is None]
    W.require(capture['kind']==spatial.KIND and capture['adc_digest']==stats['adc_digest']
              and capture['count']==rec['count'] and rec['status']==capture['status']==stats['status']
              and [r['id'] for r in rows]==list(range(1,len(rows)+1))
              and len(rows)-len(accepted)==stats['rejected_rise_count']
              and len(accepted)==stats['accepted_trigger_count']==capture['committed']==rec['committed']
              and len(accepted)==len(rec['cards']),'Keep every measured window with its original readout.')
    for row,card in zip(accepted,rec['cards'],strict=True):
        m = row['measured']
        W.require(all(row[k]==card[k] for k in ('id','trigger_time_ns','flags'))
                  and all(m[k]==card[k] for k in ('rise_end_ns','candidate','guard_contact_ids',
                         'x_collecting_strips','y_collecting_strips','x_sum_keV','y_sum_keV'))
                  and m['energy_flags']==card['event_energy_flags'],'Match the original accepted trigger and contact marks.')
    for row in rows:
        if row['window_status']=='captured':
            spatial.inputs.window_volts(row['measured'])
    if rec['missing']:
        checkpoint = rec['checkpoint']
        W.require(rec['status']=='open' and rec['count'] is None and not checkpoint['finalized']
                  and min(x['onset_ns'] for x in rec['missing'])==capture['input_watermark_ns']==checkpoint['input_watermark_ns']
                  and capture['checkpoint_sha256']==spatial.inputs.selection._digest(W.encoded(checkpoint)),
                  'Keep the unfinalized clock before the first missing input.')
    else:
        W.require(rec['status']=='completed' and rec['count']==len(accepted) and rec['checkpoint'] is None,
                  'Complete only a fully available view.')
    return dict(contexts=len(rows),captured=sum(r['window_status']=='captured' for r in rows),
                overlap_components=len(capture['overlap']),shared=sum(len(g['ids'])>1 for g in capture['overlap']))


def run(schedule,native,folder):
    table = read(schedule)
    cfg,clocks,plans,duration,tail = stream.inputs(table['declaration'])
    producer = bind(Path(__file__))
    windows = bind(Path(spatial.__file__))
    W.require(table['kind']==stream.KIND+'_schedule' and table['producer']==bind(Path(stream.__file__))
              and (table['exposure_ns'],table['tail_ns'])==(duration,tail)
              and all(x in cfg['inputs'] for x in (producer,windows))
              and not (folder/'COMPLETE.json').exists(),'Use a new schedule declared for measured windows.')
    folder.mkdir(exist_ok=True,parents=True)
    views = {}
    with ExitStack() as stack:
        store = mixed.Currents()
        items = {key:[] for key in clocks['co']}
        for k,plan in plans.items():
            done = read(native[k])
            W.require(done['plan']==cfg['plans'][k] and done['native_response_identity']==plan['native_response_identity'],
                      'Use the sealed native responses for the declared clock.')
            for name,rows in store.attach(stack,k,done,plan,clocks[k]).items():
                key = name if k=='co' else clocks[k][name]['view']
                items[key].extend(rows)
        for j,(key,rows) in enumerate(items.items()):
            rows.sort(key=lambda item:item[0])
            W.require([[t,*r['source_parent_identity']] for t,r in rows]==table['order'][key],
                      'Keep every delayed group in the original time order.')
            path = folder/f'view-{j}.json'
            identity = dict(view=key,schedule=schedule,native=native,producer=producer,observer=windows)
            if not path.exists():
                rec = record(rows,store,plans['co']['native_channels'],duration+tail,cfg['noise_seeds'][key])
                save(path,dict(**identity,recording=rec))
            data = W.read(path)
            W.require(all(data[k]==v for k,v in identity.items()),'Resume only the original measured view.')
            rec = data['recording']
            info = verify(rec)
            views[key] = dict(record=bind(path),status=rec['status'],count=rec['count'],committed=rec['committed'],
                              missing=rec['missing'],committed_candidates=sum(c['candidate'] for c in rec['cards']),
                              spatial=info)
            print(key,rec['status'],rec['committed'],info,flush=True)
    return save(folder/'COMPLETE.json',dict(kind=stream.KIND,producer=producer,observer=windows,
        schedule=schedule,native=native,live_time_ns=duration+tail,recordings=views,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('schedule','co-native','ba-native','output'):
        parser.add_argument('--'+flag,type=Path,required=True)
    args = parser.parse_args()
    dest = args.output.resolve()
    W.require(dest.is_relative_to(W.ROOT/'.local'),'Keep the signed waveforms local.')
    run(bind(args.schedule),dict(co=bind(args.co_native),ba=bind(args.ba_native)),dest)
