"""Ordered two-vertex physical measure for the existing empirical photon model.

At an exterior isotropic source s, first vertex r1 and second vertex r2, let
R=|r1-s|, L=|r2-r1|, and c1 be the propagation-direction dot product. The
existing empirical joint model supplies angular density a(c1) in sr^-1 and
conditional discrete atom mass p_j(c1), with intermediate photon energy E_j.
The density with respect to d^3r1 d^3r2 and counting measure on atom j is

  T_passive * mu_C(E0) exp(-mu_tot(E0) l1)/(4 pi R^2)
  * a(c1) p_j(c1) * exp(-mu_tot(E_j) L)/L^2
  * mu_photo(E_j)                                      [absorption].

For escape replace the last factor by mu_C(E_j) k_E(E_j,Eout) <T_exit>_phi,
where Eout=E_j-E2, k_E is the existing normalized canonical Klein-Nishina
energy density, and |dc2/dE2|=m_e/Eout^2. This integrates the unobserved
outgoing azimuth over 2 pi. Absorption fixes E2=E_j (a delta in energy);
escape additionally has measure dE2 and units mm^-6 keV^-1. Absorption has
units mm^-6. Do not evaluate absorption as a density in dE2.

This is the nominal single-photon, point-deposit, homogeneous convex active
Ge model used by the empirical Sobol normalizer, with the same initialized
rates and optional canonical passive survival. It includes no Gaussian energy
measurement, onset prior, ADC selection, cascade or transport-validation claim.
The caller handles site-order alternatives and proposal densities. Conditional
atom masses must remain in both the target and any atom-sampling proposal.
"""
from __future__ import annotations

import math
import sys

import numpy as np

import gegi_empirical_compton_joint as joint
import gegi_first_compton_arrival as arrival
import gegi_photon_continuation as photon
from gegi_point_source_response import first_compton_state


def conditional_atoms(kernel, incident_keV, cosine, *, model=None):
    """Expose joint_nodes' original atom indices, without merging or trimming.

    atom_index is local to this incident line and angle, in the unchanged
    joint_nodes order. It is not an energy-bin ID or a globally stable atom ID.
    Missing empirical support is unknown; zero angular density is physical zero.
    A reusable model must be joint.angular_model for this exact kernel/line.
    """
    nodes = joint.joint_nodes(kernel, incident_keV, cosine, model)
    result = dict(status=nodes['status'], incident_keV=float(incident_keV), cosine=float(cosine),
                  angular_density_per_sr=nodes['angular_density_per_sr'], conditional_mass=None, atoms=[])
    if nodes['weights'] is None:
        return result
    energies, weights = nodes['outgoing_energies_keV'], nodes['weights']
    mass = math.fsum(weights)
    if (not np.isfinite(energies).all() or np.any((energies <= 0) | (energies > incident_keV)) or
            not np.isfinite(weights).all() or np.any(weights < 0) or
            not math.isclose(mass, 1., rel_tol=0., abs_tol=8*np.finfo(float).eps)):
        raise ValueError('Require physical empirical atoms and unchanged unit conditional mass')
    result['conditional_mass'] = mass
    result['atoms'] = [dict(atom_index=i, intermediate_keV=float(e), first_deposit_keV=float(incident_keV-e),
                            conditional_atom_mass=float(p)) for i, (e, p) in enumerate(zip(energies, weights, strict=True))]
    return result


def _raw(log_value):
    return None if log_value > math.log(sys.float_info.max) else math.exp(log_value)


def _branch(status, *, log_density=None, zero=False, unknown_log_bound=None, unbounded_unknown=False):
    """JSON-safe logs distinguish physical zero, underflow and unknown support."""
    return dict(status=status,
                density_per_emitted_photon=_raw(log_density) if log_density is not None else (0. if zero else None),
                log_density_per_emitted_photon=log_density,
                unknown_density_upper_bound=(None if unbounded_unknown else
                                             _raw(unknown_log_bound) if unknown_log_bound is not None else 0.),
                log_unknown_density_upper_bound=unknown_log_bound)


def evaluate(*, crystal, source_mm, first_mm, second_mm, incident_keV, kernel, atom_index,
             rate_at, outgoing_total, coefficient_support_keV, second_deposit_keV=None,
             source_model=None, azimuth_samples=256, angular_model=None):
    """Evaluate one empirical atom at arbitrary ordered latent vertices.

    rate_at(E) returns PhotonRates and outgoing_total(E) returns mm^-1. The
    closed coefficient_support_keV interval declares their initialized domain;
    no endpoint clamping or extrapolation occurs. Unknown exit rates retain the
    unattenuated escape density as a conservative upper bound (0<=T_exit<=1).
    Other missing model/rate support has no invented finite bound. Zero support
    returns density 0/log None; unknown returns density/log None and an explicit
    unknown bound. A finite log remains available if its raw density underflows.

    second_deposit_keV requests the escape branch; None leaves it unrequested.
    The absorption branch always reports its deterministic second deposit. The
    full empirical energy atoms, rather than free first-Compton kinematics,
    determine both deposited energies. Onset/time priors remain caller factors.
    """
    points = np.asarray([source_mm, first_mm, second_mm], dtype=float)
    support = np.asarray(coefficient_support_keV, dtype=float)
    if (points.shape != (3, 3) or not np.isfinite(points).all() or support.shape != (2,) or
            not np.isfinite(support).all() or not 0 < support[0] <= support[1] or
            not math.isfinite(incident_keV) or incident_keV <= 0 or
            type(atom_index) is not int or atom_index < 0 or type(azimuth_samples) is not int or azimuth_samples < 1 or
            (second_deposit_keV is not None and not math.isfinite(second_deposit_keV))):
        raise ValueError('Declare finite positions, positive line/support, integer atom index and azimuth count')
    source, first, second = points
    path = arrival.incoming_ge_path(crystal, source, first)
    if path['source_region'] != 'outside_ge':
        raise ValueError('This physical density requires a fixed exterior source')
    result = dict(incident_keV=float(incident_keV), atom_index=atom_index,
                  absorption_measure='d3r1 d3r2 times atom counting measure; mm^-6; E2 fixed at intermediate_keV',
                  escape_measure='d3r1 d3r2 dE2 times atom counting measure; mm^-6 keV^-1',
                  absorption=_branch('not_evaluated'), escape=_branch('not_requested'))

    def both(status, *, zero=False):
        result['status'] = status
        result['absorption'] = _branch(status, zero=zero, unbounded_unknown=not zero)
        if second_deposit_keV is not None:
            result['escape'] = _branch(status, zero=zero, unbounded_unknown=not zero)
        return result

    if path['geometry_status'] != 'ge_path_computed':
        return both(path['geometry_status'], zero=True)
    normals, offsets = crystal
    if float(np.min(offsets-normals@second)) < -1e-9:
        return both('second_vertex_outside_ge', zero=True)
    if source_model is not None and not source_model.admissible(source):
        return both('source_outside_canonical_domain', zero=True)
    # This shared primitive supplies the geometric angle only. Its free-electron
    # intermediate energy is deliberately not used for the empirical first step.
    state = first_compton_state(source, first, second, incident_keV)
    length = state['site_separation_mm']
    cosine = state['first_scatter_cosine']
    atoms = conditional_atoms(kernel, incident_keV, cosine, model=angular_model)
    result.update(first_scatter_cosine=cosine, site_separation_mm=length,
                  angular_density_per_sr=atoms['angular_density_per_sr'], empirical_status=atoms['status'])
    if atoms['angular_density_per_sr'] == 0.:
        return both('zero_empirical_angular_density', zero=True)
    if not atoms['atoms']:
        return both(atoms['status'])
    if atom_index >= len(atoms['atoms']):
        raise ValueError('atom_index is outside the unchanged conditional atom roster')
    atom = atoms['atoms'][atom_index]
    intermediate, mass = atom['intermediate_keV'], atom['conditional_atom_mass']
    result.update(atom, conditional_atom_count=len(atoms['atoms']), conditional_mass=atoms['conditional_mass'])
    if mass == 0.:
        return both('zero_conditional_atom_mass', zero=True)
    lo, hi = support
    if not lo <= incident_keV <= hi or not lo <= intermediate <= hi:
        return both('unknown_incident_or_intermediate_coefficients')
    first_rates, second_rates = rate_at(incident_keV), rate_at(intermediate)
    if first_rates is None or second_rates is None:
        return both('unknown_incident_or_intermediate_coefficients')
    first_arrival = arrival.first_compton_arrival(crystal, source, first, first_rates,
                                                source_model=source_model, incident_keV=incident_keV)
    result['first_arrival'] = first_arrival
    log_arrival = first_arrival['log_first_compton_per_emitted_photon_mm3']
    if log_arrival is None or log_arrival == -math.inf:
        return both('zero_first_compton_or_passive_transmission', zero=True)
    if not math.isfinite(log_arrival):
        raise ValueError('The initialized arrival/passive model returned a nonfinite log density')
    log_path = (log_arrival+math.log(atoms['angular_density_per_sr'])+math.log(mass)
                -second_rates.total_per_mm*length-2*math.log(length))
    result.update(status='evaluated', second_total_rate_per_mm=second_rates.total_per_mm,
                  absorption_second_deposit_keV=intermediate, azimuth_samples=azimuth_samples)
    result['absorption'] = (_branch('computed', log_density=log_path+math.log(second_rates.photoelectric_per_mm))
                            if second_rates.photoelectric_per_mm else _branch('zero_photoelectric_rate', zero=True))
    if second_deposit_keV is None:
        return result
    outgoing = intermediate-second_deposit_keV
    minimum = intermediate/(1+2*intermediate/photon.ELECTRON_REST_KEV)
    result.update(escape_second_deposit_keV=float(second_deposit_keV), escape_outgoing_keV=float(outgoing),
                  escape_outgoing_support_keV=[minimum, intermediate])
    if not minimum <= outgoing <= intermediate:
        result['escape'] = _branch('zero_second_compton_kinematic_support', zero=True)
        return result
    if not second_rates.compton_per_mm:
        result['escape'] = _branch('zero_second_compton_rate', zero=True)
        return result
    energy_density = photon.outgoing_density_per_keV(intermediate, outgoing)
    cosine2 = photon._outgoing_cosine(intermediate, outgoing)
    unattenuated = log_path+math.log(second_rates.compton_per_mm)+math.log(energy_density)
    result.update(second_scatter_cosine=cosine2, second_angle_energy_jacobian_per_keV=photon.ELECTRON_REST_KEV/outgoing**2,
                  normalized_second_kn_energy_density_per_keV=energy_density)
    if not lo <= outgoing <= hi:
        result['escape'] = _branch('unknown_exit_rate', unknown_log_bound=unattenuated)
        return result
    exit_rate = outgoing_total(outgoing)
    if exit_rate is None:
        result['escape'] = _branch('unknown_exit_rate', unknown_log_bound=unattenuated)
        return result
    survival, log_survival = photon.azimuth_survival(crystal, second, (second-first)/length, cosine2,
                                                    exit_rate, samples=azimuth_samples, include_log=True)
    result.update(exit_total_rate_per_mm=float(exit_rate), azimuth_survival=survival)
    result['escape'] = _branch('computed', log_density=unattenuated+log_survival)
    return result
