"""Predict the same two-pole conditional ADC window as ConditionalWindow.

For each contact, the two observed nonrail pre bins imply independent
U_i~Uniform(bin_i), E_i~Normal(0,sigma^2), Z_i=U_i-E_i. Z is the noiseless
pre-sample mean vector, not a fitted pole amplitude. At predicted times the
analog is signal+Bpost@Z+independent original Gaussian noise. The conditioned
pre analog is U itself: its noise must not be added a second time.

This samples an isolated-history window conditional on its two pre codes and
the existing flat two-pole amplitude measure. It does not generate the full
acquisition context or connect the normal candidate selector. No extra ADC
quantization-noise approximation or pole fit is introduced.
"""
from __future__ import annotations

import numpy as np

import gegi_candidate_adc_window as window

KIND = 'gegi_conditional_adc_predictive_v1'
SCOPE = ('Conditional isolated-history ADC window given the two original nonrail pre codes. '
         'Both homogeneous poles are integrated, contacts are independent, and post times share pole uncertainty. '
         'No full acquisition context, ongoing prehistory current or normal selector normalization is supplied.')


def _signal(prepared, signal_mean_V):
    if not isinstance(prepared, window.ConditionalWindow):
        raise TypeError('Use an existing validated ConditionalWindow object.')
    signal = np.asarray(signal_mean_V, dtype=float)
    # Exactly the existing ConditionalWindow signal boundary; no likelihood call.
    if signal.shape != prepared.codes.shape or not np.isfinite(signal).all():
        raise ValueError('Supply finite unquantized all34 signal means at every original window time.')
    if np.any(signal[:, prepared.pre] != 0.):
        raise ValueError('Every supported signal mean must be exactly zero at the fixed strictly pre-signal samples.')
    post = np.flatnonzero(~np.isin(np.arange(signal.shape[1]), prepared.pre))
    return signal, post


def draw_window(prepared, signal_mean_V, *, count, seed):
    """Return codes(n,34,T), noiseless pre_means_V(n,34,2), analog_V(n,34,T).

    Same count/seed reproduces the arrays. Contact ID c uses PCG64([seed,c]),
    independently of other contacts' codes or signal. The original digitizer
    handles all ties and clipping tails, once, after generating the analog.
    """
    signal, post = _signal(prepared, signal_mean_V)
    if type(count) is not int or count < 1:
        raise ValueError('count must be a positive integer.')
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('seed must be an unsigned 64-bit integer.')
    step = window.digital._LSB_V; sigma = window.kernel.SIGMA_V
    centers = prepared.codes[:, prepared.pre]*step
    analog = np.empty((count, 34, signal.shape[1]), dtype=float)
    pre_means = np.empty((count, 34, 2), dtype=float)
    for contact in range(34):
        rng = np.random.Generator(np.random.PCG64([seed, contact+1]))
        # Sample inside the conditioning bin so ties-to-even preserves its original code.
        lower = np.nextafter(centers[contact]-step/2, centers[contact])
        upper = np.nextafter(centers[contact]+step/2, centers[contact])
        u = rng.uniform(lower, upper, size=(count, 2))
        z = u-rng.normal(0., sigma, size=(count, 2))
        pre_means[:, contact] = z
        analog[:, contact, prepared.pre] = u
        analog[:, contact, post] = (signal[contact, post]+z@prepared.basis[post].T+
                                   rng.normal(0., sigma, size=(count, len(post))))
    codes = window.digital._digitize(analog)[0]
    return {'kind': KIND, 'codes': codes, 'pre_means_V': pre_means, 'analog_V': analog,
            'pre_signal_indices': prepared.pre.copy(), 'seed': seed, 'count': count,
            'rng': 'Independent contact streams PCG64([uint64_seed,contact_id])',
            'units': {'codes': 'original signed ADC codes', 'pre_means_V': 'V', 'analog_V': 'V'}, 'scope': SCOPE}


def conditional_moments(prepared, signal_mean_V):
    """Return analog mean(34,T), common covariance(T,T), and Z moments.

    Q=LSB^2/12; V=Q+sigma^2. Cov(Z)=V I2. Cov(post)=V Bpost Bpost^T+
    sigma^2 I; Cov(pre)=Q I2; Cov(pre,post)=Q Bpost^T. These are unquantized
    analog moments, not moments of the clipped integer codes. Cross-contact
    covariance is zero in this declared conditional model.
    """
    signal, post = _signal(prepared, signal_mean_V)
    q = window.digital._LSB_V**2/12
    variance = q+window.kernel.SIGMA_V**2
    centers = prepared.codes[:, prepared.pre]*window.digital._LSB_V
    mean = signal+centers@prepared.basis.T
    covariance = np.zeros((signal.shape[1], signal.shape[1]))
    covariance[np.ix_(prepared.pre, prepared.pre)] = q*np.eye(2)
    covariance[np.ix_(post, post)] = variance*(prepared.basis[post]@prepared.basis[post].T)+window.kernel.SIGMA_V**2*np.eye(len(post))
    covariance[np.ix_(prepared.pre, post)] = q*prepared.basis[post].T
    covariance[np.ix_(post, prepared.pre)] = q*prepared.basis[post]
    return {'kind': KIND, 'mean_analog_V': mean, 'cov_analog_V2': covariance,
            'mean_pre_means_V': centers, 'cov_pre_means_V2': variance*np.eye(2),
            'pre_signal_indices': prepared.pre.copy(), 'contact_independence': True,
            'units': {'mean_analog_V': 'V', 'cov_analog_V2': 'V^2',
                      'mean_pre_means_V': 'V', 'cov_pre_means_V2': 'V^2'}, 'scope': SCOPE}
