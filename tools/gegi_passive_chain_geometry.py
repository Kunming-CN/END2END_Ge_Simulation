"""Material points and finite paths in the existing canonical GeGI geometry.

No geometry is written or transported. The supplied GDML must have exactly the
canonical compiler/asset identity already required by gegi_passive_source.load.
Al paths reuse the six real coaxial parts, Ge uses the actual GDML halfspaces,
air is outside the outer envelope but inside the world, and vacuum is the
remaining path. No negative residual or overlap is clipped into a valid path.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import math
from pathlib import Path

import numpy as np

import gegi_passive_source as passive

W = passive.W
KIND = 'gegi_canonical_material_paths_v1'
MATERIALS = ('G4_Ge', 'G4_Al', 'G4_AIR', 'vacuum')
BOUNDARY_MM = 1.e-9  # Same conservative Ge-boundary scale as existing arrival code.


def _point(value):
    try:
        point = np.asarray(value, dtype=float)
        return point if point.shape == (3,) and np.isfinite(point).all() else None
    except (TypeError, ValueError):
        return None


class CanonicalMaterialPaths:
    """Read one exact canonical model; ``identity`` is a public dictionary."""
    def __init__(self, root, geometry_binding):
        self.root = Path(root).resolve()
        W.require(self.root == W.ROOT and type(geometry_binding) is dict and
            set(geometry_binding) == {'ref', 'sha256'},
            'Use this existing project and an explicit canonical GDML ref/SHA256 binding.')
        path = W.safe_path(self.root, geometry_binding['ref'])
        W.require(path.is_file() and W.sha(path) == geometry_binding['sha256'], 'The declared canonical GDML is absent or changed.')
        self.asset, self.layout = passive.canonical_geometry()
        from gegi_geometry import ASSET, MODEL_SHA, TRANSFORM, gdml_text, load_model
        from gegi_photon_continuation import ge_halfspaces_from_gdml
        model = load_model(self.root)
        canonical_sha = hashlib.sha256(gdml_text(model, self.asset).encode()).hexdigest()
        W.require(canonical_sha == geometry_binding['sha256'] and self.asset['world']['material'] == 'G4_AIR' and
            self.asset['radiation_material']['geant4_material'] == 'G4_Al' and
            len(self.layout['parts']) == 6 and all(part['material'] == 'G4_Al' for part in self.layout['parts']),
            'Only the actual canonical GeGI asset/compiler GDML and its six Al parts are supported; no inferred geometry is substituted.')
        self.crystal = ge_halfspaces_from_gdml(path)
        self.world_half_width_mm = float(self.asset['world']['half_width_mm'])
        self._domain = passive.SourceModel(self.asset, self.layout, {}, provenance={
            'role': 'source_admissible_only_no_material_coefficients'})
        asset_path = self.root/ASSET
        self.identity = {'kind': KIND, 'geometry': deepcopy(geometry_binding),
            'asset': {'ref': ASSET, 'sha256': W.sha(asset_path)},
            'native_model': {'ref': 'models/GeGI_3D.yaml', 'sha256': MODEL_SHA},
            'canonical_gdml_sha256': canonical_sha, 'coordinate_transform': deepcopy(TRANSFORM),
            'coordinate_frame': 'canonical_transport_world_mm', 'length_unit': 'mm',
            'materials': list(MATERIALS), 'vacuum_material_in_gdml': 'G4_Galactic',
            'world': deepcopy(self.asset['world']), 'outer_envelope': deepcopy(self.layout),
            'boundary_tolerance_mm': BOUNDARY_MM,
            'boundary_policy': 'Point labels within the existing 1e-9 mm surface scale are unknown. Isolated segment crossings/endpoints have zero path measure; positive-length surface-coincident paths are unknown.',
            'source_domain': 'Unchanged gegi_passive_source.SourceModel.admissible: canonical exterior-envelope clearance and world_half_width-1 mm screen.',
            'path_rule': 'air=L-outer_envelope; Al=sum(six original tubes); Ge=actual GDML convex clipping; vacuum=L-air-Al-Ge.',
            'source_sha256': {ref: W.sha(self.root/ref) for ref in (
                'tools/gegi_passive_chain_geometry.py', 'tools/gegi_passive_source.py',
                'tools/gegi_photon_continuation.py', 'transport/gegi_geometry.py')},
            'scope': 'Existing dimensioned-front/nominal-body canonical cryostat, with pure-Al alloy approximation. Geometry paths only: no rates, scatter kernel, target, transport, native or experimental validation.'}

    def source_admissible(self, point):
        """Use the original canonical source screen without modifying its domain."""
        p = _point(point)
        return False if p is None else self._domain.admissible(p)

    def _world_inside(self, point):
        return bool(np.all(np.abs(point) < self.world_half_width_mm))

    @staticmethod
    def _tube_state(point, part):
        radius = math.hypot(float(point[0]), float(point[1])); z = float(point[2])
        low, high = part['rmin_mm'], part['rmax_mm']; z0, z1 = part['zmin_mm'], part['zmax_mm']
        if radius > high+BOUNDARY_MM or low > 0. and radius < low-BOUNDARY_MM or z < z0-BOUNDARY_MM or z > z1+BOUNDARY_MM:
            return 'outside'
        if radius < high-BOUNDARY_MM and (low == 0. or radius > low+BOUNDARY_MM) and z0+BOUNDARY_MM < z < z1-BOUNDARY_MM:
            return 'inside'
        return 'boundary'

    def _envelope(self):
        return {'rmin_mm': 0., 'rmax_mm': self.layout['vacuum_radius_mm'],
            'zmin_mm': self.layout['vacuum_z_bounds_mm'][0], 'zmax_mm': self.layout['vacuum_z_bounds_mm'][1]}

    def material_at(self, point):
        """Strict volume label, or None for boundary, outside world or ambiguity."""
        p = _point(point)
        if p is None or not self._world_inside(p) or self.world_half_width_mm-float(np.max(np.abs(p))) <= BOUNDARY_MM:
            return None
        normals, offsets = self.crystal; margins = offsets-normals@p
        ge = 'outside' if np.any(margins < -BOUNDARY_MM) else 'inside' if np.all(margins > BOUNDARY_MM) else 'boundary'
        envelope = self._tube_state(p, self._envelope())
        parts = [self._tube_state(p, part) for part in self.layout['parts']]
        if ge == 'boundary' or envelope == 'boundary' or 'boundary' in parts:return None
        aluminium = sum(state == 'inside' for state in parts)
        if aluminium > 1 or ge == 'inside' and aluminium or envelope == 'outside' and (aluminium or ge == 'inside'):
            return None
        if ge == 'inside':return 'G4_Ge'
        if aluminium:return 'G4_Al'
        return 'vacuum' if envelope == 'inside' else 'G4_AIR'

    def _ge_interval(self, start, delta):
        lower, upper = 0., 1.
        boundary_parallel = excluded_parallel = False
        normals, offsets = self.crystal
        for normal, wall in zip(normals, offsets, strict=True):
            margin = float(wall-normal@start); direction = float(normal@delta)
            if direction == 0.:
                if margin < -BOUNDARY_MM:return None, False
                if abs(margin) <= BOUNDARY_MM:
                    boundary_parallel = True
                    excluded_parallel |= margin < 0.
                continue
            crossing = margin/direction
            if not math.isfinite(crossing):raise ValueError('A Ge halfspace crossing is not numerically representable.')
            if direction > 0.:upper = min(upper, crossing)
            else:lower = max(lower, crossing)
            if lower >= upper:return None, False
        return (None if excluded_parallel else (lower, upper)), boundary_parallel

    @staticmethod
    def _surface_coincident(start, end, part, path_length):
        if path_length > 0. and any(abs(float(start[2])-z) <= BOUNDARY_MM and abs(float(end[2])-z) <= BOUNDARY_MM
               for z in (part['zmin_mm'], part['zmax_mm'])):return True
        if (np.array_equal(start[:2], end[:2]) and
            min(max(start[2], end[2]), part['zmax_mm']) > max(min(start[2], end[2]), part['zmin_mm'])):
            radius = math.hypot(float(start[0]), float(start[1]))
            return any(r > 0. and abs(radius-r) <= BOUNDARY_MM for r in (part['rmin_mm'], part['rmax_mm']))
        return False

    def world_exit(self, start, direction):
        """Trace from an interior vertex to the first world face along a unit ray."""
        p, u = _point(start), _point(direction)
        if p is None or u is None or not math.isclose(math.hypot(*u), 1., rel_tol=0., abs_tol=1e-12):
            raise ValueError('Declare a finite vertex and a unit outgoing direction in world coordinates.')
        if not self._world_inside(p):
            return {'status': 'unknown_exit_origin', 'reason': 'The exit vertex is outside the open world.'}
        width = self.world_half_width_mm
        # Use the reciprocal distance so near-parallel components never
        # require division by an arbitrarily small direction cosine.
        inverse = [abs(float(v))/(width-math.copysign(1., v)*float(x))
                   for x, v in zip(p, u, strict=True)]
        first = max(inverse)
        end = p+u/first
        for i, value in enumerate(inverse):
            if value == first:
                end[i] = math.copysign(width, u[i])
        return self._segment(p, end, world_exit=True)

    def segment(self, start, end):
        return self._segment(start, end, world_exit=False)

    def _segment(self, start, end, *, world_exit):
        """Partition a finite nonzero segment wholly inside the convex world box.

        Raw negative residuals and overlap evidence remain in unknown results.
        The conservation tolerance bounds only the final Float64 summation;
        it never changes/clips a material length or certifies geometry accuracy.
        """
        p, q = _point(start), _point(end)
        result = {'status': 'unknown_invalid_segment', 'length_mm': None,
            'paths_mm': {material: None for material in MATERIALS}, 'reason': None,
            'start_mm': None if p is None else p.tolist(), 'end_mm': None if q is None else q.tolist(),
            'geometry': deepcopy(self.identity['geometry']), 'part_paths_mm': {}, 'overlaps': []}
        if (p is None or q is None or not self._world_inside(p) or
                (float(np.max(np.abs(q))) != self.world_half_width_mm if world_exit else not self._world_inside(q))):
            result['reason'] = 'Use interior endpoints except for the first world-face crossing of an escape ray.'
            return result
        delta = q-p; length = float(np.linalg.norm(delta)); result['length_mm'] = length
        if not math.isfinite(length) or length <= 0.:
            result.update(status='unknown_degenerate_segment', reason='The original segment needs nonzero finite representable length.')
            return result
        try:
            envelope = self._envelope()
            envelope_length = float(passive.cylinder_path_mm(p, q, envelope['rmax_mm'], envelope['zmin_mm'], envelope['zmax_mm']))
            interval, ge_boundary = self._ge_interval(p, delta)
            ge = 0. if interval is None else (interval[1]-interval[0])*length
            result['ge_segment_parameter_interval'] = None if interval is None else list(interval)
            result['outer_envelope_path_mm'] = envelope_length
            surface = ge_boundary or self._surface_coincident(p, q, envelope, envelope_length)
            for part in self.layout['parts']:
                outer = float(passive.cylinder_path_mm(p, q, part['rmax_mm'], part['zmin_mm'], part['zmax_mm']))
                inner = float(passive.cylinder_path_mm(p, q, part['rmin_mm'], part['zmin_mm'], part['zmax_mm']))
                value = float(passive.tube_path_mm(p, q, part))
                result['part_paths_mm'][part['name']] = value
                if inner > outer:
                    result['overlaps'].append({'kind': 'invalid_nested_cylinder_lengths', 'part': part['name'],
                        'outer_mm': outer, 'inner_mm': inner, 'unclipped_tube_mm': outer-inner})
                surface |= self._surface_coincident(p, q, part, value)
            aluminium = math.fsum(result['part_paths_mm'].values()); air = length-envelope_length
            # The envelope is measured directly. Recovering it via length-air
            # loses low bits when a long external ray ends in the outer wall.
            # Keep negative residuals and the original independent balance test.
            vacuum = math.fsum((envelope_length, -aluminium, -ge))
            result['paths_mm'] = {'G4_Ge': ge, 'G4_Al': aluminium, 'G4_AIR': air, 'vacuum': vacuum}
            if interval is not None:
                a, b = p+interval[0]*delta, p+interval[1]*delta
                for part in self.layout['parts']:
                    overlap = float(passive.tube_path_mm(a, b, part))
                    if overlap > 0.:result['overlaps'].append({'kind': 'Ge_Al_overlap', 'part': part['name'], 'length_mm': overlap})
                normals, offsets = self.crystal
                surface |= any(abs(float(wall-normal@p)) <= BOUNDARY_MM and abs(float(wall-normal@q)) <= BOUNDARY_MM
                    for normal, wall in zip(normals, offsets, strict=True))
            parts = self.layout['parts']
            for index, first in enumerate(parts):
                for second in parts[index+1:]:
                    common = {'rmin_mm': max(first['rmin_mm'], second['rmin_mm']), 'rmax_mm': min(first['rmax_mm'], second['rmax_mm']),
                        'zmin_mm': max(first['zmin_mm'], second['zmin_mm']), 'zmax_mm': min(first['zmax_mm'], second['zmax_mm'])}
                    if common['rmax_mm'] > common['rmin_mm'] and common['zmax_mm'] > common['zmin_mm']:
                        overlap = float(passive.tube_path_mm(p, q, common))
                        if overlap > 0.:result['overlaps'].append({'kind': 'Al_part_overlap', 'parts': [first['name'], second['name']], 'length_mm': overlap})
            values = list(result['paths_mm'].values())
            residual = math.fsum(values)-length
            eps = np.finfo(float).eps; gamma = 5.*eps/(1.-5.*eps)
            tolerance = gamma*math.fsum([length, *(abs(value) for value in values)])
            result.update(length_balance_residual_mm=residual, summation_roundoff_bound_mm=tolerance,
                surface_coincident=bool(surface), endpoint_materials=[self.material_at(p), self.material_at(q)])
            if not all(math.isfinite(value) for value in [*values, envelope_length, residual]):
                result.update(status='unknown_nonfinite_material_paths', reason='A primitive returned nonfinite material lengths.')
            elif result['overlaps']:
                result.update(status='unknown_material_overlap', reason='The saved raw lengths indicate overlapping material regions or invalid nested-cylinder arithmetic.')
            elif surface:
                result.update(status='unknown_boundary_segment', reason='A positive-length part of the segment lies on a material surface within the explicit boundary policy.')
            elif any(value < 0. for value in values) or envelope_length < 0. or envelope_length > length or abs(residual) > tolerance:
                result.update(status='unknown_material_length_balance', reason='Negative lengths or nonconservation are retained, never silently clamped.')
            else:result.update(status='known', reason=None)
        except (ValueError, FloatingPointError, OverflowError) as error:
            result.update(status='unknown_material_path_arithmetic', reason=str(error))
        return result
