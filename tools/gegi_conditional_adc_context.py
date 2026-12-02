"""Two-pole ADC prediction conditional on every observed pre-signal code.

The coordinates are noiseless means at the earliest two pre times. All pre
bins constrain their continuous posterior. Gaussian rejection sampling uses
the exact original bin density; quadrature is used only for likelihood ratios.
"""
from __future__ import annotations

import math

import numpy as np

import gegi_candidate_adc_window as window

KIND = 'gegi_conditional_two_pole_adc_context_v1'
SCOPE = ('Conditional isolated-history ADC context given all original nonrail pre-signal codes. '
         'The two homogeneous pole states are integrated and contacts are independent. '
         'Ongoing unmodeled prehistory current, trigger-alignment selection and a full-selector normalizer are not supplied.')


class ConditionalContext:
    """Retain the observed context while conditioning on all its pre codes."""
    def __init__(self, codes, times_ns, onset_support_ns=(-40., 20.), *,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1e-6):
        window._validate_window(codes, times_ns)
        self.codes = np.array(codes, copy=True)
        self.times_ns = np.asarray(times_ns, dtype=float).copy()
        support = np.asarray(onset_support_ns, dtype=float)
        if support.shape != (2,) or not np.isfinite(support).all() or support[0] >= support[1]:
            raise ValueError('Declare the complete finite increasing onset support.')
        self.pre = np.flatnonzero(self.times_ns < support[0])
        if len(self.pre) < 2:
            raise ValueError('The two-pole context requires at least two strictly pre-signal samples.')
        digital = window.digital
        if np.any((self.codes[:, self.pre] == digital._ADC_MIN) | (self.codes[:, self.pre] == digital._ADC_MAX)):
            raise ValueError('All conditioning pre codes must be nonrail.')
        if (len(quadrature_orders) < 2 or any(type(n) is not int or n < 1 for n in quadrature_orders) or
                any(b <= a for a, b in zip(quadrature_orders, quadrature_orders[1:])) or
                not math.isfinite(quadrature_log_tolerance) or quadrature_log_tolerance <= 0.):
            raise ValueError('Declare increasing independent quadrature orders and a positive absolute log tolerance.')
        self.orders = tuple(quadrature_orders); self.tolerance = quadrature_log_tolerance
        self.post = np.flatnonzero(self.times_ns >= support[0])
        poles = np.exp(-self.times_ns[:, None]/np.asarray(window.POLE_TAUS_NS))
        coordinate_poles = poles[self.pre[:2]]
        determinant = float(np.linalg.det(coordinate_poles))
        if not math.isfinite(determinant) or determinant == 0.:
            raise ValueError('The two pre-signal coordinate times must have a finite full-rank pole basis.')
        self.basis = np.linalg.solve(coordinate_poles.T, poles.T).T
        self.basis[self.pre[:2]] = np.eye(2)
        step = digital._LSB_V; sigma = window.kernel.SIGMA_V
        # d2 log(B)/dmean2=(Var[V|bin]-sigma^2)/sigma^4, with Var[V|bin]<=LSB^2/4.
        # Thus the log-pre Hessian <= -P; its anchor value and gradient plus
        # the quadratic -P term give a global Gaussian rejection envelope.
        m = 1.-step**2/(4.*sigma**2)
        if not m > 0.:
            raise ValueError('The declared Gaussian rejection envelope requires LSB^2 < 4*sigma^2.')
        design = self.basis[self.pre]
        precision = m/sigma**2*(design.T@design)
        covariance = np.linalg.inv(precision)
        envelopes = {}; self._envelopes = []
        for row in self.codes[:, self.pre]:
            key = row.tobytes()
            if key not in envelopes:
                anchor = np.linalg.lstsq(design, row*step, rcond=None)[0]
                logp, derivatives = window._bin_gradient(row, design@anchor)
                gradient = design.T@derivatives
                envelopes[key] = {'anchor': anchor, 'gradient': gradient, 'precision': precision,
                    'covariance': covariance, 'center': anchor+covariance@gradient,
                    'log_density_at_anchor': float(logp.sum())}
            self._envelopes.append(envelopes[key])
        self._pre_integral_cache = {}
        self.contract = {'pre_signal_indices': self.pre.tolist(),
            'pre_signal_times_ns': self.times_ns[self.pre].tolist(),
            'pre_mean_coordinate_indices': self.pre[:2].tolist(),
            'pre_mean_coordinate_times_ns': self.times_ns[self.pre[:2]].tolist(),
            'onset_support_ns': support.tolist(), 'pole_taus_ns': list(window.POLE_TAUS_NS),
            'noise_sigma_V': sigma, 'lsb_V': step, 'conditioned_codes': int(34*len(self.pre)),
            'amplitude_measure': 'Flat Lebesgue measure on both homogeneous pole amplitudes; the same measure in numerator and denominator.',
            'conditional_integral': 'Full-context exact-bin integral divided by the all-pre-code integral; the common LSB^2 coordinate scale cancels.',
            'posterior_sampler': 'Continuous exact-bin posterior with a strong-concavity Gaussian rejection envelope.',
            'envelope_curvature_factor': m, 'scope': SCOPE}

    def _signal(self, signal_mean_V):
        signal = np.asarray(signal_mean_V, dtype=float)
        if signal.shape != self.codes.shape or not np.isfinite(signal).all():
            raise ValueError('Supply finite unquantized all34 signal means at every original context time.')
        if np.any(signal[:, self.pre] != 0.):
            raise ValueError('Every supported signal mean must be exactly zero at all strictly pre-signal samples.')
        return signal

    def log_likelihood(self, signal_mean_V):
        """Divide the full original-bin integral by the all-pre-bin integral."""
        signal = self._signal(signal_mean_V); channels = []; full_cache = {}
        for contact in range(34):
            pre_codes = self.codes[contact, self.pre]; pre_key = pre_codes.tobytes()
            if pre_key not in self._pre_integral_cache:
                self._pre_integral_cache[pre_key] = window._channel_integral(pre_codes, np.zeros(len(self.pre)),
                    self.basis[self.pre], self.orders, self.tolerance)
            pre = self._pre_integral_cache[pre_key]
            full_key = (self.codes[contact].tobytes(), signal[contact].tobytes())
            if full_key not in full_cache:
                full_cache[full_key] = window._channel_integral(self.codes[contact], signal[contact],
                    self.basis, self.orders, self.tolerance)
            full = full_cache[full_key]
            known = full['status'] == pre['status'] == 'completed'
            channels.append({'contact_id': contact+1, 'status': 'completed' if known else 'unknown_quadrature',
                'log_probability': full['log_probability']-pre['log_probability'] if known else None,
                'full_window_integral': full, 'pre_signal_integral': pre})
        known = all(row['status'] == 'completed' for row in channels)
        return {'kind': KIND, 'status': 'completed' if known else 'unknown_quadrature',
            'log_probability': math.fsum(row['log_probability'] for row in channels) if known else None,
            'per_contact': channels, 'conditioning': self.contract, 'scope': SCOPE}

    def draw(self, signal_mean_V, *, count, seed, batch_size=256):
        """Draw a continuous pre-state posterior, then original-noise ADC codes."""
        from scipy.stats import truncnorm
        signal = self._signal(signal_mean_V)
        if type(count) is not int or count < 1 or type(batch_size) is not int or batch_size < 1:
            raise ValueError('count and batch_size must be positive Python integers.')
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError('seed must be an unsigned 64-bit integer.')
        step = window.digital._LSB_V; sigma = window.kernel.SIGMA_V
        pre_design = self.basis[self.pre]; post_design = self.basis[self.post]
        analog = np.empty((count, 34, self.codes.shape[1]), dtype=float)
        pre_means = np.empty((count, 34, 2), dtype=float); diagnostics = []
        for contact in range(34):
            rng = np.random.Generator(np.random.PCG64([seed, contact+1]))
            envelope = self._envelopes[contact]
            lower_factor = np.linalg.cholesky(envelope['covariance'])
            accepted = 0; attempts = 0; maximum_log_ratio = -math.inf
            while accepted < count:
                size = min(batch_size, count-accepted)
                proposed = envelope['center']+rng.standard_normal((size, 2))@lower_factor.T
                delta = proposed-envelope['anchor']
                log_envelope = (envelope['log_density_at_anchor']+delta@envelope['gradient']-
                    .5*np.einsum('ni,ij,nj->n', delta, envelope['precision'], delta))
                log_target = window.kernel.adc_log_probabilities(
                    self.codes[contact, self.pre][None, :], proposed@pre_design.T).sum(axis=1)
                log_ratio = log_target-log_envelope
                maximum_log_ratio = max(maximum_log_ratio, float(log_ratio.max()))
                if maximum_log_ratio > 1e-9:
                    raise RuntimeError(f'Gaussian rejection envelope failed for contact {contact+1}, seed {seed}, '
                                       f'after {attempts+size} proposals: maximum log ratio {maximum_log_ratio:.17g}.')
                with np.errstate(divide='ignore'):
                    keep = np.log(rng.random(size)) <= log_ratio
                retained = proposed[keep]; number = len(retained)
                pre_means[accepted:accepted+number, contact] = retained
                accepted += number; attempts += size
            centers = self.codes[contact, self.pre]*step
            lower = np.nextafter(centers-step/2, centers)
            upper = np.nextafter(centers+step/2, centers)
            for start in range(0, count, batch_size):
                stop = min(start+batch_size, count); z = pre_means[start:stop, contact]
                mean_pre = z@pre_design.T
                analog[start:stop, contact, self.pre] = truncnorm.rvs(
                    (lower-mean_pre)/sigma, (upper-mean_pre)/sigma, loc=mean_pre, scale=sigma, random_state=rng)
                analog[start:stop, contact, self.post] = (signal[contact, self.post]+z@post_design.T+
                    rng.normal(0., sigma, size=(stop-start, len(self.post))))
            diagnostics.append({'contact_id': contact+1, 'attempts': attempts, 'accepted': accepted,
                'acceptance_fraction': accepted/attempts, 'max_log_acceptance_ratio': maximum_log_ratio})
        codes = window.digital._digitize(analog)[0]
        return {'kind': KIND, 'codes': codes, 'analog_V': analog, 'pre_means_V': pre_means,
            'sampler_diagnostics': {'method': 'Continuous Gaussian-envelope rejection with exact ADC-bin target.',
                'batch_size': batch_size, 'per_contact': diagnostics,
                'total_attempts': sum(row['attempts'] for row in diagnostics),
                'total_accepted': sum(row['accepted'] for row in diagnostics),
                'scope': 'Adaptive stopping after the requested accepted draws. Acceptance fractions measure sampling cost, not an independent fixed-N binomial validation.'},
            'conditioning': self.contract, 'seed': seed, 'count': count,
            'units': {'codes': 'original signed ADC codes', 'analog_V': 'V', 'pre_means_V': 'V'}, 'scope': SCOPE}
