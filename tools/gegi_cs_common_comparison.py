"""Compare sealed source hypotheses on the two anonymous common-readout measurements."""
from __future__ import annotations

import argparse
from pathlib import Path

from gegi_observed_stream_range import NAMES,bind,read
from gegi_observation_control import W,preserve


def compare(report):
    """Maximum absolute discrepancy over all shared banks and categories, separately per hypothesis."""
    joint = report['cs_readout']
    points = [None,*report['points'][1:]]
    views = report['views']
    covered = {i for i,v in enumerate(views) if v['stop_ns']>0}
    W.require(joint['status']=='reference_rates' and len(views)==3 and len(points)==5
              and {v['pose'] for v in joint['banks']}==covered
              and [(v['key'],v['pose']) for v in joint['banks']]==[(v['key'],v['pose']) for v in report['banks']],
              'Keep all settled views and all five hypotheses.')
    rows = []
    for column,point in enumerate(points):
        residuals = {}
        for block in joint['banks']:
            prediction = block['predictions'][column]
            view = views[block['pose']]
            W.require(prediction['point']==point and len(prediction['mean'])==len(view['patterns'])==5,
                      'Keep the declared column and all measured trigger categories.')
            residuals[block['key']] = [x-y for x,y in zip(view['patterns'],prediction['mean'],strict=True)]
        score = max((abs(x) for row in residuals.values() for x in row),default=None)
        rows.append(dict(point=point,by_bank=residuals,maximum=score if len(covered)==3 else None))
    best = min((r['maximum'] for r in rows if r['maximum'] is not None),default=None)
    return dict(id=report['id'],stop_ns=[v['stop_ns'] for v in views],settled=[sum(v['patterns']) for v in views],
                pending=[len(v['pending_ids']) for v in views],scores=rows,
                minimizers=[r['point'] for r in rows if best is not None and r['maximum']==best])


def join(capture,files):
    source = read(capture)
    cfg = read(source['declaration'])
    protocol = read(cfg['cohort'])
    controls = [read(link) for link in files]
    W.require(source['kind']=='gegi_m5_common_holdout_v1' and len(controls)==2 and
              all(r['cs_common']==protocol['common'] and r['cs_delays']==protocol['delays']
                  and r['co_Bq']==protocol['rates'][0] and r['cs_clock']['cs_Bq']==protocol['cs_Bq']
                  for r in controls),'Keep both analyses at the fixed rates and original calibration.')
    comparisons = [compare(r) for r in controls]
    pairs = {}
    for label,ref,row,report in zip(protocol['recording_order'],files,comparisons,controls,strict=True):
        path = W.safe_path(W.ROOT,ref['ref'])
        receipt = W.read(path.parent/'COMPLETE.json')
        observed = path.parent/'observation.json'
        sample_ref = source['pairs'][label]['samples']
        digital = read(sample_ref)
        slot = W.safe_path(W.ROOT,sample_ref['ref']).parent
        fitted = W.read(slot/'positions'/'COMPLETE.json')
        W.require(receipt['result_sha256']==ref['sha256'] and receipt['id']==report['id']
                  and W.sha(observed)==receipt['observation_sha256']==report['observation_sha256']
                  and read(fitted['declaration'])['samples']==sample_ref
                  and W.read(slot/'reference.json')==W.read(observed) and W.read(slot/'receipt.json')==receipt
                  and [v['committed'] for v in report['views']]==[digital['views'][k]['committed'] for k in NAMES],
                  'Join each sealed observation to its own anonymous samples only after scoring.')
        pairs[label] = dict(row,result=ref,configured=protocol['endpoint'] if label=='mixed' else None)
    return dict(kind='gegi_m5_common_holdout_comparison_v1',producer=bind(Path(__file__)),capture=capture,
                protocol=cfg['cohort'],pairs=pairs,labels=controls[0]['labels'],scope=protocol['comparison'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--results',type=Path,nargs=2,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    target = args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local') and not target.exists(),'Keep the first paired comparison.')
    preserve(target,join(bind(args.capture),[bind(path) for path in args.results]))
