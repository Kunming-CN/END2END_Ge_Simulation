"""Common-source distance sets from selected, sealed measured interactions.

The quantifier is "there exists a direction and an allowed branch per event".
A direction witnessing a whole shell gives an inner radial bound. Exclusion
requires eliminating the entire sphere. Numerical boundary cells stay open.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform

import numpy as np

import gegi_candidate_records as records
import gegi_candidate_storage as storage
import gegi_incident_geometry as incident
import gegi_passive_source as passive
import scenario_workflow as W


KIND = 'gegi_measured_common_source_range_v1'
ABSORPTION = 'measured_sum_absorption'
ESCAPE = 'declared_line_escape'
FILES = ('gegi_common_source_range.py', 'gegi_candidate_records.py', 'gegi_candidate_storage.py',
         'gegi_incident_geometry.py', 'gegi_incident_hypotheses.py', 'gegi_imaging.py',
         'gegi_passive_source.py')
ASSET = 'scenarios/assets/gegi_cryostat_v1.json'
# These are numerical subdivision resolutions, independent of physical width.
FACE_RESOLUTION = 1 / 128
RELATIVE_RADIAL_RESOLUTION = .01
GUARD = 1e-10


def sources():
    return {name: W.sha(Path(__file__).with_name(name)) for name in FILES} | {
        name: W.sha(W.ROOT/name) for name in ('transport/gegi_geometry.py', ASSET)}


def settings(radius_min_mm, radius_max_mm, tolerance_deg, hypothesis, incident_energies_keV):
    def positive(x):
        return type(x) in (int, float) and math.isfinite(x) and x > 0

    W.require(all(map(positive, (radius_min_mm, radius_max_mm, tolerance_deg)))
              and radius_min_mm < radius_max_mm and tolerance_deg <= 180,
              'Enter positive increasing distances and a half-width up to 180 degrees.')
    lines = incident_energies_keV
    W.require(type(lines) is list and all(map(positive, lines)) and len(set(lines)) == len(lines)
              and ((hypothesis == ABSORPTION and not lines) or (hypothesis == ESCAPE and lines)),
              'Use the measured sum alone or give distinct positive escape-line energies in keV.')
    return dict(radial_search_mm=[radius_min_mm, radius_max_mm], tolerance_deg=tolerance_deg,
                hypothesis=hypothesis, incident_energies_keV=lines,
                relative_radial_resolution=RELATIVE_RADIAL_RESOLUTION,
                cube_face_half_width_resolution=FACE_RESOLUTION)


def event_geometry(row, model):
    """Retain every node and order, without assigning a probability to a line."""
    measure = row['position_measure']
    nodes = measure['nodes']
    W.require(measure['kind'] == 'gegi_joint_position_measure_v1' and
              math.isclose(math.fsum(n['weight'] for n in nodes) + measure['unknown_mass'],
                           1., rel_tol=0, abs_tol=2e-12),
              'Use a complete sealed position measure for each original ID.')
    branches = []
    missing = list(measure['unknown_components'])
    for n, pair in zip(nodes, row['pairings'], strict=True):
        key = dict(alternative_index=n['alternative_index'], node_index=n['node_index'])
        W.require(all(pair[k] == v for k, v in key.items()) and pair['nominal_mass'] == n['weight'] > 0
                  and pair['site_energies_keV'] == n['energies_keV'],
                  'Position nodes and measured pairings differ.')
        if len(n['positions_mm']) != 2:
            missing.append(dict(**key, weight=n['weight'], reason='no_two_site_geometry'))
            continue
        if model['hypothesis'] == ABSORPTION:
            orders = [(None, o['order'], o['status'], o if o['status'] == 'available' else None)
                      for o in pair['orders']]
        else:
            evaluated = incident.escape_geometry(n['energies_keV'], model['incident_energies_keV'], n['positions_mm'])
            orders = [(line['incident_energy_keV'], o['site_index_order'], o['geometry_status'], o['cone'])
                      for line in evaluated['incident_line_hypotheses'] for o in line['two_resolved_scatter_escape_orders']]
        for line, order, status, cone in orders:
            item = dict(**key, node_weight=n['weight'], order=list(order), incident_keV=line,
                        energies_keV=n['energies_keV'], status=status, cone=None)
            if cone is not None:
                vertex, axis = cone['vertex_mm'], cone['axis']
                W.require(vertex == n['positions_mm'][order[0]] and len(axis) == len(vertex) == 3
                          and all(map(math.isfinite, vertex)) and abs(math.hypot(*axis)-1.) < 1e-10
                          and 0 <= cone['half_angle_deg'] <= 180, 'Invalid finite-vertex cone.')
                item['cone'] = {k: cone[k] for k in records.PLANE.GEOMETRY_KEYS}
            branches.append(item)
    available = sum(b['cone'] is not None for b in branches)
    unavailable = sum(b['status'] in ('no_usable_cone', 'coincident_fitted_positions',
                                      'no_saved_waveform_positions') for b in branches)
    unknown = math.fsum(m['weight'] for m in missing)
    return dict(original_trigger_id=row['original_trigger_id'], fit_status=row['fit_status'],
                trigger_time_ns=row['trigger_time_ns'], archive_adc_sha256=row['archive_adc_sha256'],
                archive_record_sha256=row['archive_record_sha256'], original_projected_mass=row['projected_mass'],
                original_unresolved_mass=row['unresolved_mass'], unknown_components=missing,
                unknown_node_mass=unknown, branches=branches, available_branches=available,
                unavailable_branches=unavailable, status='represented' if available else
                'no_admissible_branch' if branches and not unknown and not unavailable else 'unknown')


def _roots():
    # Each chart is a square on one signed face of the unit cube.
    return np.vstack((np.eye(3), -np.eye(3))), np.tile(np.arange(3), 2)


def _children(points, axes, half):
    child = np.repeat(points, 4, axis=0)
    axis = np.repeat(axes, 4)
    i = np.arange(len(child))
    child[i, (axis+1) % 3] += np.tile([-half, -half, half, half], len(points))
    child[i, (axis+2) % 3] += np.tile([-half, half, -half, half], len(points))
    return child, axis


def _turn(rad, distance):
    """A ball of radius rad at distance d subtends asin(rad/d) if rad < d."""
    return np.where(rad < distance, np.arcsin(np.minimum(1., rad/np.maximum(distance, GUARD))), math.pi)


class ShellSearch:
    """Bound all directions at once, then bisect only unresolved radial bands."""

    def __init__(self, events, model, domain):
        self.domain = domain
        self.tol = math.radians(model['tolerance_deg'])
        self.events = []
        for event in events:
            ids = [i for i, branch in enumerate(event['branches']) if branch['cone'] is not None]
            cones = [event['branches'][i]['cone'] for i in ids]
            vertex = np.array([c['vertex_mm'] for c in cones])
            axis = np.array([c['axis'] for c in cones])
            theta = np.radians([c['half_angle_deg'] for c in cones])
            self.events.append((event['original_trigger_id'], ids, vertex, axis, theta, np.linalg.norm(vertex, axis=1)))
        self.max_vertex = max(float(e[-1].max()) for e in self.events)

    def _screen(self, u, delta, lo, hi):
        if lo is None:
            return np.ones(len(u), bool), np.ones(len(u), bool)
        # The cylinder and the world box both contain the origin. Along a
        # fixed ray it suffices to check the inner and outer ends respectively.
        z0, z1 = self.domain['vacuum_z_bounds_mm']
        radius = self.domain['vacuum_radius_mm']
        world = self.domain['world_half_width_mm'] - 1.
        xy = np.hypot(u[:, 0], u[:, 1])
        z = u[:, 2]
        largest = np.abs(u).max(axis=1)
        def exterior(r, pad):
            return (((xy+pad)*r > radius+1e-6) | ((z+pad)*r > z1+1e-6) | ((z-pad)*r < z0-1e-6))
        possible = exterior(hi, delta+GUARD) & ((largest-delta-GUARD)*lo < world)
        witness = exterior(lo, -GUARD) & ((largest+GUARD)*hi < world)
        return possible, witness

    def _bound(self, u, delta, lo, hi):
        possible, witness = self._screen(u, delta, lo, hi)
        # S = r*u. The vertex ray is parallel to u - vertex/r.
        q0, q1 = (0., 0.) if lo is None else (1./hi, 1./lo)
        chosen = []
        for tid, ids, vertex, axis, theta, lengths in self.events:
            ray = u[:, None, :] - vertex*((q1+q0)/2)
            distance = np.linalg.norm(ray, axis=2)
            dot = np.einsum('ijk,jk->ij', ray, axis)
            angle = np.arctan2(np.linalg.norm(np.cross(ray, axis), axis=2), dot)
            residual = np.abs(angle-theta)
            radial = lengths*((q1-q0)/2)
            # Normalizing points on a single cube face is 1-Lipschitz.
            # Add the inverse-radius and face displacements before bounding
            # angular change. Near a vertex retain every ambiguous patch.
            lower = residual - _turn(radial+delta+GUARD, distance)
            possible &= np.any(lower <= self.tol+GUARD, axis=1)
            if not possible.any():
                return possible, None
            upper = residual + _turn(radial+GUARD, distance) + GUARD
            best = upper.argmin(axis=1)
            worst = upper[np.arange(len(u)), best]
            witness &= worst <= self.tol
            chosen.append((tid, ids, best, worst))
        if not witness.any():
            return possible, None
        index = int(np.flatnonzero(witness)[0])
        direction = u[index]
        evidence = dict(direction=direction.tolist(),
                        matches=[dict(original_trigger_id=tid, branch_index=ids[best[index]],
                                      max_residual_bound_deg=math.degrees(worst[index]))
                                 for tid, ids, best, worst in chosen])
        if lo is not None:
            evidence.update(start_mm=(lo*direction).tolist(), end_mm=(hi*direction).tolist())
        return possible, evidence

    def shell(self, lo=None, hi=None):
        points, axes = _roots()
        half = 1.
        radial = 0. if lo is None else self.max_vertex*(1./lo-1./hi)/2
        can_split = lo is not None and hi-lo > RELATIVE_RADIAL_RESOLUTION*lo
        while True:
            keep = []
            delta = math.sqrt(2.)*half
            # Limit transient arrays, never the number of cells or hypotheses.
            batch = max(1, 32768//max(len(e[1]) for e in self.events))
            for start in range(0, len(points), batch):
                p = points[start:start+batch]
                u = p/np.linalg.norm(p, axis=1)[:, None]
                possible, witness = self._bound(u, delta, lo, hi)
                if witness is not None:
                    return dict(status='compatible', witness=witness)
                keep.append(possible)
            keep = np.concatenate(keep)
            if not keep.any():
                return dict(status='excluded')
            if half <= FACE_RESOLUTION or (can_split and delta <= radial):
                return dict(status='undecided')
            half /= 2
            points, axes = _children(points[keep], axes[keep], half)

    def bands(self, low, high):
        # Outside the extreme world corners and inside the inscribed sphere
        # there can be no external source. This also avoids singular 1/r.
        z0, z1 = self.domain['vacuum_z_bounds_mm']
        inner = min(-z0, z1, self.domain['vacuum_radius_mm'])
        outer = math.sqrt(3.)*(self.domain['world_half_width_mm']-1.)
        if low < inner:
            yield dict(radial_mm=[low, min(high, inner)], status='excluded')
        stack = [(max(low, inner), min(high, outer))]
        while stack:
            lo, hi = stack.pop()
            if lo >= hi:
                continue
            result = self.shell(lo, hi)
            if result['status'] == 'undecided' and hi-lo > RELATIVE_RADIAL_RESOLUTION*lo:
                mid = math.sqrt(lo*hi)
                stack.extend(((mid, hi), (lo, mid)))
            else:
                yield dict(radial_mm=[lo, hi], **result)
        if high > outer:
            yield dict(radial_mm=[max(low, outer), high], status='excluded')


def summarize(events, model, domain):
    missing = [e['original_trigger_id'] for e in events if e['status'] == 'unknown']
    partial = [e['original_trigger_id'] for e in events if e['status'] != 'unknown'
               and (e['unknown_node_mass'] or e['unavailable_branches'])]
    represented = [e for e in events if e['status'] != 'unknown']
    result = dict(selected_original_trigger_ids=[e['original_trigger_id'] for e in events],
                  modeled_original_trigger_ids=[e['original_trigger_id'] for e in represented],
                  unknown_original_trigger_ids=missing, partially_unknown_original_trigger_ids=partial,
                  full_group_status='unavailable_missing_geometry' if missing or partial else 'conditional_geometry_only',
                  source_position_mm=None, source_distance_mm=None, confidence_interval_mm=None,
                  full_adc_inference='numerically_unresolved', bands=[], radial_summary=[], far_field=None)
    low, high = model['radial_search_mm']
    if len(represented) < 2:
        result.update(status='insufficient_measured_events', full_group_status='insufficient_measured_events')
        return result
    if any(not e['available_branches'] for e in represented):
        bands = [dict(radial_mm=[low, high], status='excluded')]
        far = dict(status='excluded')
    else:
        search = ShellSearch(represented, model, domain)
        bands = list(search.bands(low, high))
        far = search.shell()
    merged = result['radial_summary']
    for band in bands:
        if merged and merged[-1]['status'] == band['status']:
            merged[-1]['radial_mm'][1] = band['radial_mm'][1]
        else:
            merged.append(dict(status=band['status'], radial_mm=list(band['radial_mm'])))
    states = {b['status'] for b in bands}
    result.update(bands=bands, far_field=far,
                  status='compatible_ranges' if 'compatible' in states else
                         'unresolved_geometry' if 'undecided' in states else 'no_compatible_range_in_domain')
    return result


def run(path, model, expected_sha256):
    path = Path(path)
    raw = path.read_bytes()
    W.require(hashlib.sha256(raw).hexdigest() == expected_sha256, 'The saved map changed. Reopen it.')
    saved = json.loads(gzip.decompress(raw))
    selection = saved['candidate_analysis']
    bindings = saved['input_sha256']
    archive = path.parent/storage.ARCHIVE_NAME
    W.require(saved['kind'] == records.PLANE.PLANE_KIND and selection['kind'] == records.ANALYSIS_KIND
              and selection['scope'] == records.SELECTED_SCOPE and
              selection['selected_original_trigger_ids'] == selection['interaction_original_trigger_ids']
              and W.sha(archive) == bindings['candidate_store']
              and W.sha(path.parent/'candidate-acquisition.json') == bindings['acquisition'],
              'Use a selected map of sealed interactions from the original measured acquisition.')
    _, rows = records.saved_events(saved, archive, require_full_scope=False)
    events = [event_geometry(row, model) for row in rows]
    asset, layout = passive.canonical_geometry()
    domain = dict(world_half_width_mm=asset['world']['half_width_mm'],
                  vacuum_radius_mm=layout['vacuum_radius_mm'], vacuum_z_bounds_mm=layout['vacuum_z_bounds_mm'],
                  origin_mm=[0., 0., 0.], frame=asset['coordinate_convention'])
    return dict(kind=KIND, status='complete', input_sha256=expected_sha256, input_bindings=bindings,
                acquisition_selection=saved['selection'], source_sha256=sources(), model=model,
                software=dict(python=platform.python_version(), numpy=np.__version__),
                interaction_result_bindings=selection['interaction_result_bindings'], domain=domain,
                events=events, geometry=summarize(events, model, domain),
                interpretation='One external point shared by the represented events. At each radius at least '
                    'one direction and one supported order, node and allowed line per event must fit. '
                    'Different events may use different declared lines. Node weights are provenance only. '
                    'Uncertain cells remain undecided. The far field is an angular limit outside the finite world. '
                    'No unique source estimate, ADC likelihood, calibrated uncertainty or physical event independence.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--imaging', required=True, type=Path)
    parser.add_argument('--imaging-sha256', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--radius-min-mm', required=True, type=float)
    parser.add_argument('--radius-max-mm', required=True, type=float)
    parser.add_argument('--tolerance-deg', required=True, type=float)
    parser.add_argument('--hypothesis', required=True, choices=(ABSORPTION, ESCAPE))
    parser.add_argument('--incident-keV', type=float, nargs='+', default=[], dest='lines')
    args = parser.parse_args()
    W.require(not args.output.exists(), 'Preserve the saved range. Choose a fresh output.')
    model = settings(args.radius_min_mm, args.radius_max_mm, args.tolerance_deg, args.hypothesis, args.lines)
    result = run(args.imaging, model, args.imaging_sha256)
    W.write(args.output, result, fresh=True)
    print(json.dumps({k: result['geometry'][k] for k in ('status', 'full_group_status', 'radial_summary')}))


if __name__ == '__main__':
    main()
