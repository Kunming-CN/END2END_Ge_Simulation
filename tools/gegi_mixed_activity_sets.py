"""Coupled Cs and Co activities for a single previously scored count-stop recording."""
from __future__ import annotations

from bisect import bisect_left
from contextlib import closing
import json
import math
import sqlite3

from scenario_workflow import require


def boundary_changes(region,read):
    """Explain saved rank decisions using only changes to in-window reference inputs."""
    def saved(ref):
        return read(ref)[1]
    plan = saved(saved(region['execution'])['plan'])
    store = read(saved(region['readout'])['store'],binary=True)
    changes = []
    with closing(sqlite3.connect(store.as_uri()+'?mode=ro',uri=True)) as db:
        def counts(token):
            if token in plan['reused']:
                return saved(plan['reused'][token])['value']['counts']
            row = db.execute('SELECT value FROM responses WHERE token=?',(token,)).fetchone()
            return json.loads(row[0])['counts']

        for key,column in region['columns'].items():
            ranks = saved(column)['ranks']
            for (f,before),(_,after) in zip(ranks,ranks[1:]):
                if (before==1)==(after==1):
                    continue
                paired = []
                for clock,path in zip(plan['clocks'],plan['paths'][key],strict=True):
                    j = bisect_left(path,[f])
                    if path[j][0]!=f:
                        continue
                    # At equality the old Co groups remain. Above f all tied switches apply together.
                    def groups(rows):
                        return [[r['ordinal'],r['group_index']] for r in rows if r['level']==f]
                    paired.append(dict(index=clock['index'],remove_co=groups(clock['co'][key]),
                                       add_cs=groups(clock['cs']),at=counts(path[j][1]),above=counts(path[j+1][1])))
                require(paired and all(p['remove_co'] or p['add_cs'] for p in paired),
                        'Keep all paired reference changes at a recorded fraction boundary.')
                changes.append(dict(key=key,fraction=f,rank_at=before,rank_above=after,paired=paired))
    return changes


def interval(lower,upper,left=True,right=True):
    return dict(lower=lower,upper=upper,include_lower=left,include_upper=right)


def piece(total,share,status):
    """A fraction boundary is a ray. Sum endpoints cut it at two coupled activity pairs."""
    lo,hi = total
    a,b = share['lower'],share['upper']
    left,right = share['include_lower'],share['include_upper']
    require(0<=a<=b<=1 and (a<b or left and right),'Keep each nonempty fraction cell on [0,1].')
    cs = interval(lo*a,hi*b,left,right)
    # Co decreases with the Cs fraction. Its lower edge uses the upper fraction boundary.
    co = interval(lo*(1-b),hi*(1-a),right,left)
    vertices = [[t*f,t*(1-f)] for f,t in ((a,lo),(a,hi),(b,hi),(b,lo))]
    return dict(status=status,cs_fraction=share,cs_Bq=cs,co_Bq=co,vertices_cs_co_Bq=vertices)


def project(single,region):
    """Return each piece separately. The timing interval alone carries its marginal confidence."""
    clock = single['total_activity']
    total = clock['interval_Bq']
    stop = region['complete_through']
    require(0<total[0]<=total[1]<math.inf and 0<=stop<1 and region['unresolved'][0]['level']==stop
            and region['positions_mm']==single['positions_mm'] and len(single['trigger_ids'])==sum(region['observations'])
            and region['pure_cs']['cobalt_position_mm'] is None,
            'Use the same recorded trigger set, total clock and unresolved fraction threshold.')
    columns = {}
    for key,column in region['columns'].items():
        previous = 0.
        pieces = []
        for i,band in enumerate(column['bands']):
            require(band['lower']==previous and band['include_lower']==(i==0)
                    and band['status'] in ('retained','excluded'),
                    'Preserve the original ownership of each fraction boundary.')
            share = interval(previous,band['upper'],band['include_lower'])
            pieces.append(piece(total,share,band['status']))
            previous = band['upper']
        require(previous==stop,'Do not extrapolate beyond the last complete paired comparison.')
        columns[key] = pieces
    # The unresolved interval is common to all positive-Co positions. At f=1 the Co position is undefined.
    return dict(total_Bq=total,timing_confidence=clock['confidence'],columns=columns,
                unresolved=piece(total,interval(stop,1.,False,False),'unresolved_reference'),
                pure_cs=dict(status=region['pure_cs']['status'],cobalt_position_mm=None,cs_Bq=interval(*total),
                             co_Bq=interval(0.,0.),cs_fraction=interval(1.,1.)),
                scope='The same total activity and fraction generate both activities. '
                      'These are conditional projections of the timing interval and the saved fraction test. '
                      'No joint coverage or source position is established.')
