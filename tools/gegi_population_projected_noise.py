"""Full-support Gaussian guidance projected onto the two face-sum subspace.

For each face and ADC sample, P replaces its 17 residuals by their mean.
mu_g=mu+P(y-mu), y=original signed codes*LSB. Thus only the guidance mean is
projected; covariance remains sigma^2 I in the complete 34-channel space.
Among means with each face/sample sum equal to that of y, mu_g is nearest to
mu in Euclidean norm, equivalently the minimum Gaussian Kullback-Leibler mean
shift with this same covariance. These are proposal-center constraints at the
original observed-code voltage centers, not a reduced-dimensional observation
or a face-only selector. Actual integration-variance improvement is unevaluated.
q=alpha*N(mu,sigma^2 I)+(1-alpha)*N(mu_g,sigma^2 I) uses one global label.
With delta=(mu_g-mu)/sigma, z=(v-mu)/sigma,
log(G/P)=delta.z-||delta||^2/2 and log(P/q)=-logaddexp(log(alpha),
log(1-alpha)+log(G/P)). This module never draws, quantizes, selects or saves.
The original full-channel selector/card and physical target remain unchanged;
no variance reduction or scientific convergence is established by this mean.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import gegi_population_joint_adc as joint
import gegi_pulse_stream as pulse

W = joint.W
KIND = 'gegi_population_projected_noise_v1'
PROPOSAL_KIND = 'gaussian_floor_face_sum_projected_union_shift_v1'
DENSITY_KIND = KIND+'_density'


def _faces():
    faces = [np.arange(34)[face] for face in pulse._FACES]
    W.require(len(faces) == 2 and all(len(face) == 17 for face in faces) and
        sorted(int(index) for face in faces for index in face) == list(range(34)),
        'Use the original two nonoverlapping 17-contact face sums covering all34 channels.')
    return faces


def _floor(floor_mass):
    W.require(type(floor_mass) in (int, float) and math.isfinite(floor_mass) and 0. < floor_mass < 1.,
        'Declare a positive original-Gaussian mixture floor strictly below one.')
    return float(floor_mass)


def projected_mean(mean_V, observed_codes, *, adc_lsb_V):
    """Return mu+P(y-mu) in volts without changing any observed code or noise."""
    mean = np.asarray(mean_V, dtype=float); codes = np.asarray(observed_codes)
    W.require(mean.ndim == 2 and mean.shape[0] == 34 and mean.shape[1] > 0 and
        codes.shape == mean.shape and codes.dtype.kind in 'iu' and np.isfinite(mean).all() and
        np.all(codes >= joint.digital._ADC_MIN) and np.all(codes <= joint.digital._ADC_MAX) and
        type(adc_lsb_V) in (int, float) and math.isfinite(adc_lsb_V) and adc_lsb_V > 0.,
        'Supply the complete finite mean and original-range signed ADC codes on the same 34-channel union.')
    residual = codes.astype(float)*adc_lsb_V-mean
    guide = mean.copy()
    for face in _faces():
        guide[face, :] += np.sum(residual[face, :], axis=0)[None, :]/len(face)
    W.require(np.isfinite(guide).all(), 'The projected guidance mean must remain finite in original volts.')
    return guide


def proposal_description(context, *, floor_mass, observation_binding, mean_binding):
    """Bind a new proposal to the original observation, saved mean and operator.

    The exact ref/SHA256 bindings refer to the original observation JSON and
    mean NPZ. Reading these inputs performs no likelihood/selector operation.
    Unknown complete native means remain unknown; no guide is fabricated.
    """
    alpha = _floor(floor_mass)
    W.require(isinstance(context, joint.JointPopulationADC),
        'Use the authenticated original quiet-start complete-population union context.')
    sigma = context.contract['noise_sigma_V']
    W.require(sigma == joint.kernel.SIGMA_V and sigma > 0. and
        context.contract['adc_lsb_V'] == joint.digital._LSB_V and
        joint.digital._PROFILE['optional_noise_method'] ==
            'Independent Gaussian pre-ADC sample noise with a per-contact seeded PCG64 stream.' and
        joint._read(context.root, observation_binding) == context.observation['identity'],
        'Retain the original independent Gaussian target, ADC operator and bound observation.')
    with np.load(joint._bound(context.root, mean_binding), allow_pickle=False) as archive:
        W.require(np.array_equal(archive['absolute_sample_times_ns'], context.observation['absolute_sample_times_ns']) and
            ('mean_V' in archive) == (context.mean is not None),
            'The bound saved mean must retain the original sample clock and native availability.')
        if context.mean is not None:
            W.require(joint.known._array_sha(np.asarray(archive['mean_V'], dtype=float)) ==
                joint.known._array_sha(context.mean), 'The bound mean differs from the authenticated complete population.')
    guide = (None if context.mean is None else projected_mean(context.mean,
        context.observation['codes'], adc_lsb_V=context.contract['adc_lsb_V']))
    faces = _faces(); shape = context.observation['identity']['full_shape']
    return {'kind': PROPOSAL_KIND, 'status': 'available_projected_guidance' if context.available else 'unsupported_complete_joint_factor_unavailable',
        'executable': bool(context.available),
        'floor_mass': alpha, 'noise_sigma_V': sigma, 'dimension': int(np.prod(shape)), 'full_shape': deepcopy(shape),
        'observation': deepcopy(observation_binding), 'mean': deepcopy(mean_binding),
        'common_target': deepcopy(context.contract), 'common_target_sha256': context.target_sha256,
        'physical_mean_V_sha256': None if context.mean is None else joint.known._array_sha(context.mean),
        'guide_mean_V_sha256': None if guide is None else joint.known._array_sha(guide),
        'guide_center_rule': 'mu_g=mu+P(observed_signed_codes*LSB-mu); P averages residuals over each original face at each union sample.',
        'projection': {'kind': 'orthogonal_two_face_sum_mean_projection_v1',
            'face_contact_ids': [[joint.digital.CONTACT_IDS[int(index)] for index in face] for face in faces],
            'mean_guidance_subspace_rank': 2*shape[1],
            'orthogonal_mean_rule': 'Every within-face channel difference of the physical mean is preserved; only the common face offset changes.',
            'covariance_rule': 'Full sigma^2 I over all34 contacts and all union samples, including every face-orthogonal noise direction; no rank reduction or added quantization variance.'},
        'mixture_label_scope': 'One global label for the complete deduplicated union vector.',
        'density_rule': 'q(v)=alpha*N(v;physical_mean,sigma^2 I)+(1-alpha)*N(v;face_sum_projected_mean,sigma^2 I)',
        'log_weight_upper_bound': -math.log(alpha),
        'support': 'Full real analog union space with the positive original-Gaussian floor; original clipping/rounding and full34-channel selector/card remain unchanged.',
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_pulse_stream.py': W.sha(pulse.__file__),
            'tools/gegi_exposure_stream.py': W.sha(Path(joint.__file__).with_name('gegi_exposure_stream.py')),
            **joint._sources()},
        'readout_source_sha256': deepcopy(context.observation['identity']['shared_clock_and_adc_operator']['readout_source_sha256']),
        'scope': 'A distinct normalized proposal mean only. No draw, selector, ADC score, target/observation change, variance-improvement or source-inference claim.'}


def log_density_ratio(analog_V, mean_V, guide_mean_V, *, noise_sigma_V, floor_mass):
    """Exact Gaussian densities and stable mixture log weight for one full vector."""
    alpha = _floor(floor_mass); sigma = noise_sigma_V
    analog, mean, guide = (np.asarray(value, dtype=float) for value in (analog_V, mean_V, guide_mean_V))
    W.require(type(sigma) in (int, float) and math.isfinite(sigma) and sigma > 0. and
        analog.ndim == 2 and analog.shape[0] == 34 and analog.shape[1] > 0 and
        analog.shape == mean.shape == guide.shape and
        all(np.isfinite(value).all() for value in (analog, mean, guide)),
        'Use one complete finite 34-channel analog vector, physical/projected means and original positive sigma.')
    z = (analog-mean)/sigma; zg = (analog-guide)/sigma; delta = (guide-mean)/sigma
    normalizer = int(analog.size)*math.log(sigma*math.sqrt(2.*math.pi))
    logp = -.5*float(np.sum(z*z))-normalizer
    logg = -.5*float(np.sum(zg*zg))-normalizer
    logg_over_p = float(np.sum(delta*z))-.5*float(np.sum(delta*delta))
    logq = float(np.logaddexp(math.log(alpha)+logp, math.log1p(-alpha)+logg))
    logweight = -float(np.logaddexp(math.log(alpha), math.log1p(-alpha)+logg_over_p))
    W.require(all(math.isfinite(value) for value in (logp, logg, logg_over_p, logq, logweight)) and
        logweight <= -math.log(alpha), 'Resolve finite full-space Gaussian densities without clipping the importance weight.')
    return {'kind': DENSITY_KIND, 'proposal_kind': PROPOSAL_KIND,
        'log_target_noise_density': logp, 'log_guide_noise_density': logg,
        'log_guide_over_target_density': logg_over_p,
        'log_proposal_noise_density': logq, 'log_weight': logweight,
        'dimension': int(analog.size), 'mixture_label_scope': 'One global label for the complete union vector.'}
