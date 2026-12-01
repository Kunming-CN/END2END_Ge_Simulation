"""Canonical GeGI external-source domain and unscattered incident transmission.

Lengths are mm, initialized macroscopic coefficients are mm^-1, and exp(-tau)
is dimensionless. Interactions in Al/air remove photons from this unscattered
component; their scattered contribution is not represented by this model.
"""

import csv
import hashlib
import math
from pathlib import Path
import sys

import numpy as np

import scenario_workflow as W


MODE = 'canonical-unscattered'


def cylinder_path_mm(source, targets, radius, zmin, zmax):
    """Exact segment intersection with a finite solid cylinder about global z."""
    source, targets = np.broadcast_arrays(np.asarray(source, float), np.asarray(targets, float))
    delta = targets-source
    shape = delta.shape[:-1]
    if radius <= 0. or zmax <= zmin:
        return np.zeros(shape)
    a = np.sum(delta[..., :2]**2, axis=-1)
    b = np.sum(source[..., :2]*delta[..., :2], axis=-1)
    c = np.sum(source[..., :2]**2, axis=-1)-radius**2
    moving = a > 0.
    discriminant = b*b-a*c
    radial_hit = np.where(moving, discriminant >= 0., c <= 0.)
    denominator = np.where(moving, a, 1.)
    center = -b/denominator
    width = np.sqrt(np.maximum(0., discriminant))/denominator
    radial_lo = np.where(moving, center-width, -np.inf)
    radial_hi = np.where(moving, center+width, np.inf)
    dz = delta[..., 2]
    axial_moving = dz != 0.
    axial_denominator = np.where(axial_moving, dz, 1.)
    t0, t1 = (zmin-source[..., 2])/axial_denominator, (zmax-source[..., 2])/axial_denominator
    axial_lo = np.where(axial_moving, np.minimum(t0,t1), -np.inf)
    axial_hi = np.where(axial_moving, np.maximum(t0,t1), np.inf)
    axial_hit = axial_moving | ((source[..., 2] >= zmin) & (source[..., 2] <= zmax))
    lo = np.maximum(0., np.maximum(radial_lo, axial_lo))
    hi = np.minimum(1., np.minimum(radial_hi, axial_hi))
    return np.where(radial_hit & axial_hit, np.maximum(0., hi-lo), 0.)*np.linalg.norm(delta, axis=-1)


def tube_path_mm(source, targets, part):
    outer = cylinder_path_mm(source,targets,part['rmax_mm'],part['zmin_mm'],part['zmax_mm'])
    inner = cylinder_path_mm(source,targets,part['rmin_mm'],part['zmin_mm'],part['zmax_mm'])
    return np.maximum(0.,outer-inner)


def canonical_geometry():
    # Reuse the same asset validation and layout that compiles transport GDML.
    transport = str(W.ROOT/'transport')
    if transport not in sys.path:
        sys.path.insert(0,transport)
    import gegi_geometry
    asset = gegi_geometry.load_cryostat()
    return asset, gegi_geometry.layout(asset)


class SourceModel:
    def __init__(self, asset, layout, coefficients, provenance=None):
        self.asset, self.layout, self.coefficients = asset, layout, coefficients
        self.provenance = provenance or {}

    def admissible(self, point):
        p = np.asarray(point,float)
        if p.shape != (3,) or not np.isfinite(p).all():
            return False
        z0,z1 = self.layout['vacuum_z_bounds_mm']
        return bool(np.all(np.abs(p) < self.asset['world']['half_width_mm']-1.) and
            (math.hypot(*p[:2]) > self.layout['vacuum_radius_mm']+1e-6 or p[2] < z0-1e-6 or p[2] > z1+1e-6))

    def paths_mm(self, source, targets):
        source, targets = np.asarray(source,float), np.asarray(targets,float)
        envelope = cylinder_path_mm(source,targets,self.layout['vacuum_radius_mm'],*self.layout['vacuum_z_bounds_mm'])
        paths = {part['name']:tube_path_mm(source,targets,part) for part in self.layout['parts']}
        paths['G4_AIR'] = np.maximum(0.,np.linalg.norm(targets-source,axis=-1)-envelope)
        return paths

    def clearances_mm(self, point):
        p = np.asarray(point,float)
        z0,z1 = self.layout['vacuum_z_bounds_mm']
        radial = max(0.,math.hypot(*p[:2])-self.layout['vacuum_radius_mm'])
        axial = max(0.,z0-p[2],p[2]-z1)
        world = self.asset['world']['half_width_mm']-1.-np.abs(p)
        margins = dict(radial=math.hypot(*p[:2])-self.layout['vacuum_radius_mm']-1e-6,
            below_rear=z0-p[2]-1e-6,above_front=p[2]-z1-1e-6)
        enclosure = max(margins.values())
        return dict(admissible=self.admissible(p),
            air_world_screen_clearance_mm=float(np.min(world)),
            air_world_axis_screen_clearances_mm=dict(zip('xyz',world.tolist())),
            enclosure_source_screen_margins_mm=margins,enclosure_source_screen_margin_mm=enclosure,
            limiting_screen_constraint=('air_world_'+ 'xyz'[int(np.argmin(world))] if np.min(world)<=enclosure
                                        else 'outer_enclosure_'+max(margins,key=margins.get)),
            distance_to_outer_envelope_mm=math.hypot(radial,axial),
            interpretation='Actual screen clearances, not uncertainty intervals. Radial-interior status alone '
                'does not establish an interior optimum in the complete canonical source domain.')

    def log_transmission(self, source, targets, energy):
        paths = self.paths_mm(source,targets)
        depth = self.coefficients['G4_AIR'][energy]*paths['G4_AIR']
        for part in self.layout['parts']:
            depth = depth+self.coefficients[part['material']][energy]*paths[part['name']]
        return -depth

    def ray_transmission(self, ray, energy):
        # All passive material is before Ge entry, so this factor does not
        # depend on the sampled first interaction's travel inside Ge.
        entry = ray['source']+ray['entry'][:,None]*ray['directions']
        return np.exp(self.log_transmission(ray['source'],entry,energy))

    def describe(self):
        return dict(mode=MODE, provenance=self.provenance, outer_envelope=self.layout,
            world=self.asset['world'], source_domain='Same canonical source_screen: abs(x,y,z)<world_half_width-1 mm; '
                'outside outer cylinder with 1e-6 mm clearance.',
            coefficient_units='mm^-1', path_units='mm', transmission_units='dimensionless',
            scope='Unscattered incident survival in six canonical G4_Al parts and external G4_AIR. '
                'Nominal side/rear geometry and pure-Al alloy approximation are retained. '
                'Passive-scattered photons, outgoing-passive backscatter, source capsules and ADC selection are omitted.')


def load(path, geometry, incident_lines):
    """Bind initialized material coefficients to this exact canonical geometry."""
    receipt = W.read(path)
    table = path.parent/receipt['table']['name']
    asset, layout = canonical_geometry()
    from gegi_geometry import gdml_text, load_model
    canonical_sha = hashlib.sha256(gdml_text(load_model(),asset).encode()).hexdigest()
    W.require(receipt['kind'] == 'gegi_initialized_passive_rates_v1' and receipt['primaries'] == 0
        and receipt['returncode'] == 0 and receipt['geometry_sha256'] == W.sha(geometry)
        and receipt['asset_sha256'] == W.sha(W.ROOT/'scenarios/assets/gegi_cryostat_v1.json')
        and receipt['table']['sha256'] == W.sha(table) and W.sha(geometry) == canonical_sha,
        'Passive transmission needs matching initialized canonical material rates and unchanged canonical GDML')
    coefficients = {'G4_Al':{},'G4_AIR':{}}
    with table.open(newline='') as stream:
        for row in csv.DictReader(stream):
            material, energy = row['material'], float(row['energy_keV'])
            W.require(material in coefficients and energy not in coefficients[material], 'Repeated or unsupported passive material rate')
            rates = [float(row[k+'_per_mm']) for k in ('photoelectric','compton','rayleigh','pair')]
            W.require(all(math.isfinite(v) and v >= 0. for v in rates) and math.fsum(rates)>0., 'Passive rates must be finite inverse-mm values')
            coefficients[material][energy] = math.fsum(rates)
    W.require(all(set(incident_lines) <= by_energy.keys() for by_energy in coefficients.values()),
              'Initialize both canonical passive materials at every requested exact incident energy')
    return SourceModel(asset,layout,coefficients,dict(receipt_sha256=W.sha(path), table_sha256=W.sha(table),
        geometry_sha256=W.sha(geometry), asset_sha256=receipt['asset_sha256'],
        geant4_version=receipt['geant4_version'], physics=receipt['physics']))


def add_arguments(parser):
    parser.add_argument('--source-response', choices=['ideal',MODE], default='ideal')
    parser.add_argument('--passive-rates',type=Path,help='Matching initialization-only passive-rates JSON receipt')


def from_args(args, lines):
    mode = getattr(args,'source_response','ideal')
    if mode == 'ideal':
        W.require(getattr(args,'passive_rates',None) is None, 'Choose canonical-unscattered to use passive material rates')
        return None
    W.require(mode == MODE and getattr(args,'passive_rates',None) is not None,
              'The canonical-unscattered source response needs --passive-rates')
    return load(args.passive_rates,args.geometry,lines)
