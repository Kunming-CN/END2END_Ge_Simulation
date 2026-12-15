"""Coupled Cs and Co activities for a single previously scored count-stop recording."""
from __future__ import annotations

import math

from scenario_workflow import require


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
