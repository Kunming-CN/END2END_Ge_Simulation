"""Research branch adapter and the shared pure ADC-fit position measure API."""
from __future__ import annotations

import math

from gegi_position_measure import (COORDINATES, FIT_STATE_FIELDS, KIND,
                                   covariance_nodes, fit_state, joint_measure, pair_measure)


def compile_candidate_branches(data, line, ids):
    """Return continuous (row, original_pair_order_node_weight, model, curves).

    Requires opt-in geometry_index(..., position_quadrature=True). Any positive
    unknown position/geometry mass makes its candidate unavailable, not renormalized.
    The caller must preserve unavailable candidate IDs in its population accounting.
    """
    import gegi_empirical_measured_grid as response
    weights = {(r['original_trigger_id'], p['pair_index']): p['original_pair_mass']
               for r in data.indexed['measured_triggers'] for p in r['pairs']}
    branches = {tid: [] for tid in ids}
    unknown = {tid: 0. for tid in ids}
    for row in data.indexed['branch_rows']:
        tid = row['original_trigger_id']
        if tid not in branches or row['incident_keV'] != line:
            continue
        weight = weights[tid, row['pair_index']]
        if not weight:
            continue
        measure = row.get('position_measure')
        if measure is None:
            raise ValueError('Position quadrature requires a prepared joint position measure')
        unknown[tid] += weight/2*measure['unknown_mass']
        for node in row['position_nodes']:
            mass = weight/2*node['position_node_weight']
            if node['geometry_status'] != 'available_geometry':
                unknown[tid] += mass
                continue
            key = node['curve_key']
            branches[tid].append((node, mass, data.closed[key][0]['model'], response.compiled_segments(data.closed[key])))
    for tid in ids:
        if not math.isclose(math.fsum(item[1] for item in branches[tid])+unknown[tid], 1., abs_tol=2e-12):
            raise ValueError('Original pair/order position mass is incomplete')
    return branches, unknown
