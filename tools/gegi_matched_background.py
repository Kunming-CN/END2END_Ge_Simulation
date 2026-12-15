"""Joint source region with a separate, equal-exposure initial barium measurement."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

import gegi_direct_pair_response as cascade
from gegi_midpoint import measured
from gegi_observation_control import POSES, preserve
from gegi_pose_range_response import W, bind, bound, read

KIND = 'gegi_matched_background_v1'
TRANSFER = 'equal_initial_barium_law_and_exposure'
base,paired = cascade.base,cascade.paired


def measure(cal,raw):
    # Keep all calibration tails. Share the original observation budget
    # between two three-pose datasets (36 one-sided tails per dataset).
    views = base.estimator.measured.observation(raw)
    counts = [base.counts(v['marks'],v['unknown'],cal['window_keV']) for v in views]
    return counts,[base.outer.count_limits(row,cal['tail']/2) for row in counts]


def blank_rows(cal,limits,width):
    # base.constraints puts the three common Ba vectors after both Co blocks.
    names = [k for k in cal['limits'] if k.startswith('ba')]
    W.require(set(names)=={'ba0','ba1','ba2'},'Keep three separate background response columns.')
    n = len(base.LABELS)
    blocks = np.eye(width)[-3*n:].reshape(3,n,width)
    lhs,rhs = [],[]
    for j,row in enumerate(limits):
        block = blocks[names.index('ba'+str(j))]
        for k,x in zip((*base.LABELS,'trigger'),[*block,block.sum(axis=0)],strict=True):
            low,high = row[k]
            lhs.extend([-x,x])
            rhs.extend([-low,high])
    return np.array(lhs),np.array(rhs)


def rate_interval(cal,limits,seconds):
    """Project the blank alone. First two coordinates are unused Co amplitudes."""
    n = 3+3*len(base.LABELS)
    ba = np.eye(n)[2]
    lhs,rhs = blank_rows(cal,limits,n)
    calibration = [cal['limits']['ba'+str(j)] for j in range(3)]
    design,response = blank_rows(cal,calibration,n)
    a = np.vstack((lhs,design-response[:,None]*ba))
    b = np.r_[rhs,np.zeros(len(response))]
    ends = []
    for sign in (1,-1):
        sol = linprog(sign*ba,A_ub=a,b_ub=b,method='highs')
        if sol.status==2:
            return dict(status='excluded')
        if not sol.success:
            return dict(status='undecided',reason=sol.message)
        ends.append(float(sol.x[2])/seconds)
    return dict(status='outer_interval',mean_ba_per_s=ends)


def prepare(declaration):
    cfg = read(declaration)
    cal = read(cfg['calibration'])
    raw = read(cfg['background'])
    W.require(cfg['kind']==KIND+'_declaration' and cfg['transfer']==TRANSFER
              and cal['kind']==cascade.KIND+'_calibration' and cal['producer']==bind(Path(cascade.__file__))
              and cal['solver']==bind(Path(paired.__file__)) and len(cfg['blank_exposures'])==3
              and len(set(cfg['blank_exposures']))==3 and all(type(k) is str and k for k in cfg['blank_exposures']),
              'Require a separate matched blank at all three poses and the direct-pair calibration.')
    if 'measurement' in cfg:
        source = read(cfg['measurement'])
        transport = read(source['transport'])
        clock = read(cfg['clocks'])
        rows,refs = measured(source['ba_native'],source['columns']['ba'],bound(cfg['measurement']).parent,
                             'ba',source['views'])
        W.require(transport['ba_schedule']==cfg['clocks'] and read(transport['declaration'])['inventory']==cfg['inventory']
                  and source['seconds']==raw['seconds']==clock['exposure_ns']/1e9
                  and [clock['views'][k]['view'] for k in cfg['blank_exposures']]==source['views']
                  and refs==cfg['records'] and rows==[raw['views'][k] for k in POSES],
                  'Keep the measured blank on its own clocks with every unknown parent.')
    counts,limits = measure(cal,raw)
    return dict(kind=KIND+'_blank',declaration=declaration,producer=bind(Path(__file__)),
                calibration=cfg['calibration'],background=cfg['background'],exposures=cfg['blank_exposures'],
                seconds=raw['seconds'],transfer=TRANSFER,observation_tail=cal['tail']/2,
                counts=counts,limits=limits,projection=rate_interval(cal,limits,raw['seconds']))


def constraints(cal,observed,aux,profile,a,b):
    lhs,rhs = paired.constraints(cal,observed,profile,a,b)
    extra,values = blank_rows(cal,aux,len(lhs[0]))
    # The final 36 base rows are the signal observation bounds, preceding
    # any paired differences. Check that the very same Ba columns enter there.
    width = 3*len(base.LABELS)
    offset = (lhs.shape[1]-3)//len(base.LABELS)*2*len(base.INDICATORS)
    W.require(np.array_equal(lhs[offset:offset+len(extra),-width:],extra[:,-width:]),
              'Use the same pose-specific barium means in both measurements.')
    return np.vstack((lhs,extra)),np.r_[rhs,values]


def infer(cal,blank,raw):
    W.require(blank['kind']==KIND+'_blank' and blank['producer']==bind(Path(__file__))
              and blank['transfer']==raw['transfer']==TRANSFER and blank['seconds']==raw['seconds']
              and blank['observation_tail']==cal['tail']/2 and cal==read(blank['calibration'])
              and not set(blank['exposures']).intersection(raw['signal_exposures']),
              'Use new signal exposures and a matched independent blank at equal duration.')
    counts,observed = measure(cal,raw)
    regions = {}
    for side,profile in cal['profiles'].items():
        nodes = profile['nodes']
        regions[side] = [base.segment(*constraints(cal,observed,blank['limits'],profile,a,b),a,b,raw['seconds'])
                         for a,b in zip(nodes,nodes[1:])]
    states = {v['status'] for rows in regions.values() for v in rows}
    status = ('undecided' if 'undecided' in states else 'background_permitted' if 'background_permitted' in states
              else 'excluded' if states=={'excluded'} else 'outer_projection')
    region = dict(kind=KIND+'_region',status=status,regions=regions,observations=counts,observation_limits=observed,
                  confidence=cal['confidence'],seconds=raw['seconds'],producer=bind(Path(__file__)),
                  blank=blank,signal_exposures=raw['signal_exposures'],
                  scope='Isolated first triggers. Equal initial Ba inventory law, measurement duration, detector '
                        'and poses across independent acquisitions. Joint simultaneous outer bounds.')
    return dict(region,decision=paired.decision(region))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    path = parser.parse_args().declaration.resolve()
    W.require(path.is_relative_to(W.ROOT/'.local') and not (path.parent/'COMPLETE.json').exists(),
              'Preserve the original matched background.')
    result = prepare(bind(path))
    preserve(path.parent/'COMPLETE.json',result)
    print(result['projection'],flush=True)
