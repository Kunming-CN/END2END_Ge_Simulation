"""Continuous acquisition windows and marked parent clocks for the mixed views."""
import argparse
import math
from pathlib import Path

from gegi_guided_cobalt import W, bind, bound, save
import gegi_streaming_readout as stream

KIND = 'gegi_continuous_source_clock_v1'


def read(ref):
    return W.read(bound(ref))


def integrated_seconds(end_ns, decay_per_ns):
    """Integral of exp(-lambda*t) from zero to the last possible parent birth."""
    if not decay_per_ns:
        return end_ns*1e-9
    return -math.expm1(-decay_per_ns*end_ns)*1e-9/decay_per_ns


def window(item, recorded, live_ns):
    data = read(item['record'])['recording']
    stats = data['readout']
    state = data['checkpoint']
    W.require(stats['producer_sha256']==stream.PRODUCER_SHA256 and
              item['record']==recorded['record'] and data['status']==recorded['status'] and
              data['committed']==len(data['cards'])==stats['accepted_trigger_count'] and
              data['missing']==recorded['missing'], 'Keep the original continuous acquisition.')
    opened = bool(data['missing'])
    if opened:
        end = min(x['onset_ns'] for x in data['missing'])
        W.require(not state['finalized'] and stats['status']=='open' and
                  state['input_watermark_ns']==end and state['settings']['phase_ns']==0. and
                  state['next_sample_index']==stats['sample_frames_processed'] and
                  state['buffer_first_index']*stream.legacy.SAMPLE_PERIOD_NS==recorded['end_ns'],
                  'Keep the exact open state before the missing current.')
    else:
        end = live_ns
        W.require(state is None and stats['status']=='completed' and end==recorded['end_ns'],
                  'Require the actual end of a closed trace.')
    frames = math.ceil(end/stream.legacy.SAMPLE_PERIOD_NS)
    W.require(frames==stats['sample_frames_processed'], 'Unexpected right-open sample boundary.')
    return dict(record=item['record'], open=opened, watermark_ns=end, frames=frames,
                settled_ns=recorded['end_ns'], committed=data['committed'],
                pending_groups=len(state['groups']) if opened else 0)


def mark_banks(fixed, inventory, clock):
    """A silent parent has no stored pulse, but stays in its library denominator."""
    info = read(fixed['declaration'])
    refs = dict(pilot=info['reference_native'], core=read(info['cobalt'])['native'],
                offset=fixed['native'], inventory=inventory['native'])
    names = {v['inventory']:k for k,v in inventory['recordings'].items()}
    co = {k:dict(n=r['n'],marks=[]) for k,r in fixed['calibration'].items()}
    ba = {names[k]:dict(n=len(v['births_ns']),marks=[]) for k,v in clock['views'].items()}
    identity = read(inventory['native'])['native_response_identity']
    for store,ref in refs.items():
        completed = read(ref)
        plan = read(completed['plan'])
        W.require(completed['native_response_identity']==identity,'Use the same physical charge model.')
        for row,item in zip(completed['records'],plan['groups'],strict=True):
            key,i = row['source_parent_identity']
            group = item['group']
            if store=='inventory':
                bank = ba[names[key]]
                W.require(group['transport_parent_origin_absolute_ns']==clock['views'][key]['births_ns'][i],
                          'An original inventory clock changed.')
            else:
                bank = co[key]
                if i>=bank['n']:
                    continue
                W.require(group['transport_parent_origin_absolute_ns']==0.,'Only relative cobalt clocks transfer.')
            W.require(0<=i<bank['n'] and row['source_parent_identity']==item['source_parent_identity']
                      and row['input_sha256']==item['input_sha256'] and group['group_origin_time_ns']>=0.,
                      'Keep parent identity, delay and native input together.')
            bank['marks'].append(dict(store=store,event_id=row['event_id'],group_id=row['group_id'],
                parent=[key,i],delay_ns=group['group_origin_time_ns'],input_sha256=row['input_sha256'],
                qualified=row['native_qualified'],native_status=row['native_status']))
    for name,bank in (co|ba).items():
        parents = [tuple(r['parent']) for r in bank['marks']]
        W.require(len(parents)==len(set(parents))<=bank['n'],
                  'This calibration needs one prompt group per positive parent.')
        if name in co:
            W.require(len(parents)==fixed['calibration'][name]['positive'],'Incomplete Co calibration half.')
        bank['zero'] = bank['n']-len(parents)
    return refs,co,ba


def schedule(bank, exposure_ns, end_ns, rate_per_s, decay_per_ns):
    """Poisson thinning by parent mark and first-current delay, before electronics."""
    cap = [min(exposure_ns,max(0.,end_ns-m['delay_ns'])) for m in bank['marks']]
    means = [rate_per_s*integrated_seconds(t,decay_per_ns)/bank['n'] for t in cap]
    available = math.fsum(v for v,m in zip(means,bank['marks']) if m['qualified'])
    missing = math.fsum(v for v,m in zip(means,bank['marks']) if not m['qualified'])
    return dict(end_birth_ns=cap,means=means,known=available,unavailable=missing,
                no_missing=math.exp(-missing), rate_per_s=rate_per_s,decay_per_ns=decay_per_ns)


def run(declaration,folder):
    cfg = read(declaration)
    for item in cfg['inputs']:
        bound(item)
    inventory = read(cfg['inventory'])
    clock = read(inventory['schedule'])
    fixed = read(cfg['fixed'])
    matrix = read(cfg['matrix'])
    spectra = read(cfg['spectra'])
    empty = read(inventory['prior'])
    co_study = read(cfg['co_recordings'])
    live,exposure = clock['live_time_ns'],clock['exposure_ns']
    W.require(cfg['kind']==KIND+'_declaration' and empty['prior']==cfg['co_recordings'] and
              empty['summary']['in_window']==0 and spectra['inventory']==cfg['inventory'] and
              read(co_study['declaration'])['calibration']==cfg['fixed'] and
              matrix['roster']==fixed['roster'] and matrix['poses']==inventory['poses'] and
              exposure==matrix['exposure_seconds']*1e9 and live==inventory['live_time_ns'],
              'Keep the original source clocks, geometry, readout tail and empty new-Cs condition.')
    for view in clock['views'].values():
        contract = view['checkpoint']['contract']
        W.require(contract['initial_mean_decay_rate_per_s']==cfg['ba_initial_per_s'] and
                  contract['parameters']['lambda_per_ns']==cfg['lambda_per_ns'],
                  'Use the original initial-inventory law.')
    refs,co,ba = mark_banks(fixed,inventory,clock)
    views = {}
    for case in matrix['cases']:
        for j,k in enumerate(case['views']):
            observed = window(inventory['recordings'][k],spectra['views'][k],live)
            donors = case['donors'][j]
            W.require(set(donors).isdisjoint(case['views']) and
                      set(donors)=={c['views'][j] for c in matrix['cases'] if c!=case},
                      'Hold the observed recording out of its own Ba calibration.')
            bank = dict(n=sum(ba[key]['n'] for key in donors),
                        marks=[m for key in donors for m in ba[key]['marks']])
            W.require(bank['n']==case['background'][j]['n'] and
                      sum(not m['qualified'] for m in bank['marks'])==case['background'][j]['unknown'],
                      'Retain every quiet and unavailable donor.')
            end = observed['watermark_ns']
            cobalt = {point:dict(bank=ids[j],**schedule(co[ids[j]],exposure,end,cfg['co_Bq'],0.))
                      for point,ids in fixed['roster'].items()}
            background = schedule(bank,exposure,end,cfg['ba_initial_per_s'],cfg['lambda_per_ns'])
            support = {point:c['unavailable']+background['unavailable'] for point,c in cobalt.items()}
            views[k] = dict(case_id=case['case_id'],pose=j,observation=observed,donors=donors,
                            cobalt=cobalt,background=background,expected_unavailable=support)
            print(k,observed['frames'],observed['committed'],round(background['known'],3),flush=True)
    folder.mkdir(exist_ok=True,parents=True)
    save(folder/'COMPLETE.json',dict(kind=KIND,status='continuous_clock_law',producer=bind(Path(__file__)),
        declaration=declaration,inventory=cfg['inventory'],matrix=cfg['matrix'],stores=refs,co=co,ba=ba,
        views=views,positions_mm=inventory['positions_mm'],live_ns=live,exposure_ns=exposure,scope=cfg['scope']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    run(bind(args.declaration.resolve()),args.output.resolve())
