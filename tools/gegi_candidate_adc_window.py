"""Conditional all-contact ADC-window likelihood with two unknown pole states.

The two strictly pre-signal codes condition independent channel baselines. Both
nominal homogeneous electronics poles remain free; their flat amplitude measure
cancels between the full-window and pre-signal integrals. This isolated-history
model excludes ongoing unmodeled input current and supplies no selector mass.

Writing z0,z1 for the noiseless pre-sample means, each channel's predictive mass
is integral[product_all B_code(signal + H inv(Hpre) z) dz] / LSB**2. Nonrail pre
bins make this posterior proper: each z is a uniform quantizer-bin value plus
the original Gaussian noise. The bin likelihood never adds quantization noise.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

import gegi_adc_measurement_kernel as kernel
import gegi_digital_readout as digital
import gegi_event_store as storage
import scenario_workflow as W

KIND = 'gegi_conditional_two_pole_adc_window_v1'
POLE_TAUS_NS = (float(digital._TAU), float(digital._BANDWIDTH_TAU))


def _binding(path):
    path = Path(path).resolve()
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def load_observation(path, adc_windows=None, plan=None):
    """Read the hash-bound saved candidate window without using fitted truth."""
    path = Path(path).resolve()
    adc_windows = Path(adc_windows or path.with_name('adc-windows.npz')).resolve()
    plan = Path(plan or path.with_name('plan.json')).resolve()
    observed, declaration = W.read(path), W.read(plan)
    if declaration['source_sha256']['gegi_digital_readout.py'] != W.sha(Path(digital.__file__)):
        raise ValueError('The original candidate electronics producer changed.')
    bindings = {'candidate_observation': _binding(path), 'adc-windows.npz': _binding(adc_windows)}
    for key, binding in bindings.items():
        if declaration['input_binding'][key] != binding:
            raise ValueError('Saved candidate observation/window binding changed: '+key)
    if (observed.get('status') != 'measured' or observed.get('adc_window_status') != 'captured' or
            observed['all_contact_ids'] != list(digital.CONTACT_IDS) or
            observed['original_trigger_id'] != declaration['original_trigger_id'] or
            observed['sample_time_from_trigger_ns'] != declaration['sample_time_from_trigger_ns']):
        raise ValueError('Use the complete original all34 candidate observation and timing.')
    for name, observed_key, plan_key in (
            ('archive ADC', 'archive_adc_sha256', 'original_archive_adc_sha256'),
            ('archive record', 'archive_record_sha256', 'original_archive_record_sha256'),
            ('window voltages', 'adc_window_volts_sha256', 'original_adc_window_volts_sha256')):
        if observed[observed_key] != declaration[plan_key]:
            raise ValueError('Original '+name+' identity differs from the prepared candidate.')
    with np.load(adc_windows, allow_pickle=False) as archive:
        codes = archive[str(observed['original_trigger_id'])].copy()
    times = np.asarray(observed['sample_time_from_trigger_ns'], dtype=float)
    _validate_window(codes, times)
    volts = np.asarray(codes*digital._LSB_V, dtype='<f8', order='C')
    if storage.sha(volts) != observed['adc_window_volts_sha256']:
        raise ValueError('Original signed ADC window voltage bytes changed.')
    bindings.update(plan=_binding(plan), original_archive_adc_sha256=observed['archive_adc_sha256'],
                    original_archive_record_sha256=observed['archive_record_sha256'],
                    original_adc_window_volts_sha256=observed['adc_window_volts_sha256'],
                    original_trigger_id=observed['original_trigger_id'], trigger_time_ns=observed['trigger_time_ns'],
                    card_flags=observed.get('card_flags', []), readout_flags=observed.get('readout_flags', []),
                    event_energy_flags=observed.get('event_energy_flags', []))
    return {'codes': codes, 'times_ns': times, 'bindings': bindings}


def _validate_window(codes, times):
    codes, times = np.asarray(codes), np.asarray(times, dtype=float)
    if (codes.dtype.kind not in 'iu' or codes.ndim != 2 or codes.shape[0] != 34 or
            times.ndim != 1 or codes.shape[1] != len(times) or len(times) < 3 or
            not np.isfinite(times).all() or np.any(np.diff(times) <= 0.) or
            np.any(codes < digital._ADC_MIN) or np.any(codes > digital._ADC_MAX)):
        raise ValueError('Use original in-range integer all34 codes and increasing finite window times.')


def _bin_gradient(codes, mean):
    """Derivative in analog volts of the original exact Gaussian-bin log mass."""
    from scipy.special import logsumexp
    logp = kernel.adc_log_probabilities(codes, mean)
    low = np.where(codes == digital._ADC_MIN, -np.inf, (codes-.5)*digital._LSB_V)
    high = np.where(codes == digital._ADC_MAX, np.inf, (codes+.5)*digital._LSB_V)
    a, b = (low-mean)/kernel.SIGMA_V, (high-mean)/kernel.SIGMA_V
    terms = np.stack((-.5*a*a, -.5*b*b))-.5*math.log(2.*math.pi)
    logabs, sign = logsumexp(terms, b=np.array([1., -1.])[:, None], axis=0, return_sign=True)
    return logp, sign*np.exp(logabs-logp)/kernel.SIGMA_V


def _channel_integral(codes, signal, basis, orders, tolerance):
    """Integrate in the two pre-sample mean coordinates, over all real values."""
    from scipy.optimize import minimize
    from scipy.special import logsumexp, roots_hermitenorm
    finite = (codes != digital._ADC_MIN) & (codes != digital._ADC_MAX)
    design = basis[finite]
    # This Gaussian is a numerical integration proposal only. Every target
    # evaluation below uses exact bins with the original pre-ADC noise sigma.
    root = np.linalg.cholesky(design.T@design)
    transform = kernel.SIGMA_V*np.linalg.inv(root.T)
    center = np.linalg.lstsq(design, codes[finite]*digital._LSB_V-signal[finite], rcond=None)[0]
    mapped = basis@transform

    def objective(u):
        mean = signal+basis@center+mapped@u
        logp, gradient = _bin_gradient(codes, mean)
        return -float(logp.sum()), -(mapped.T@gradient)

    optimum = minimize(objective, np.zeros(2), jac=True, method='BFGS', options={'gtol': 1e-7, 'maxiter': 100})
    if not np.isfinite(optimum.x).all() or not math.isfinite(float(optimum.fun)):
        return {'status': 'unknown_quadrature', 'reason': 'nonfinite_integration_center', 'orders': []}
    # Local curvature adjusts the proposal, without altering the likelihood.
    delta = 1e-3
    curvature = np.column_stack([(objective(optimum.x+np.eye(2)[i]*delta)[1]-
                                  objective(optimum.x-np.eye(2)[i]*delta)[1])/(2.*delta) for i in range(2)])
    curvature = (curvature+curvature.T)/2.
    center = center+transform@optimum.x
    eigenvalues, eigenvectors = np.linalg.eigh(curvature)
    if np.isfinite(eigenvalues).all() and np.all(eigenvalues > 0.):
        transform = transform@(eigenvectors/np.sqrt(eigenvalues))
    log_jacobian = float(np.linalg.slogdet(transform)[1])
    records = []; previous = None
    for order in orders:
        nodes, weights = roots_hermitenorm(order)
        grid = np.stack(np.meshgrid(nodes, nodes, indexing='ij'), axis=-1).reshape(-1, 2)
        log_weights = (np.log(weights)[:, None]+np.log(weights)[None, :]).reshape(-1)-math.log(2.*math.pi)
        means = signal[None, :]+(center[None, :]+grid@transform.T)@basis.T
        logs = kernel.adc_log_probabilities(codes[None, :], means).sum(axis=1)
        # Denominator in these coordinates is exactly LSB^2. The constant
        # Jacobian from pole amplitudes to pre-sample means cancels in the ratio.
        value = float(logsumexp(log_weights+logs+.5*(grid*grid).sum(axis=1))+
                      math.log(2.*math.pi)+log_jacobian-2.*math.log(digital._LSB_V))
        difference = None if previous is None else abs(value-previous)
        records.append({'order_per_dimension': order, 'nodes': order*order,
                        'log_probability': value, 'change_from_previous': difference})
        if difference is not None and difference <= tolerance and value <= tolerance:
            return {'status': 'completed', 'log_probability': min(value, 0.), 'orders': records,
                    'absolute_log_change': difference, 'mode_mean_at_pre_V': center.tolist(),
                    'probability_one_bound_applied': value > 0.,
                    'mode_optimizer_success': bool(optimum.success),
                    'mode_optimizer_message': str(optimum.message),
                    'mode_gradient_norm': float(np.linalg.norm(optimum.jac)),
                    'proposal_transform_V': transform.tolist()}
        previous = value
    return {'status': 'unknown_quadrature', 'reason': 'independent_orders_not_converged_or_probability_above_one',
            'orders': records, 'mode_mean_at_pre_V': center.tolist(),
            'mode_optimizer_success': bool(optimum.success), 'mode_optimizer_message': str(optimum.message)}


class ConditionalWindow:
    """Prepared observation; no fitted baseline amplitude or source truth is used."""
    def __init__(self, codes, times_ns, onset_support_ns=(-40., 20.), *,
                 quadrature_orders=(12, 24, 48), quadrature_log_tolerance=1e-6):
        _validate_window(codes, times_ns)
        self.codes = np.array(codes, copy=True)
        self.times_ns = np.asarray(times_ns, dtype=float).copy()
        support = np.asarray(onset_support_ns, dtype=float)
        if support.shape != (2,) or not np.isfinite(support).all() or support[0] >= support[1]:
            raise ValueError('Declare the complete finite increasing onset support.')
        self.pre = np.flatnonzero(self.times_ns < support[0])
        if len(self.pre) != 2:
            raise ValueError('This two-pole adapter requires exactly two strictly pre-signal samples.')
        if np.any((self.codes[:, self.pre] == digital._ADC_MIN) | (self.codes[:, self.pre] == digital._ADC_MAX)):
            raise ValueError('Conditioning rail codes have an improper flat-measure posterior; nonrail pre codes are required.')
        if (len(quadrature_orders) < 2 or any(type(n) is not int or n < 1 for n in quadrature_orders) or
                any(b <= a for a,b in zip(quadrature_orders, quadrature_orders[1:])) or
                not math.isfinite(quadrature_log_tolerance) or quadrature_log_tolerance <= 0.):
            raise ValueError('Declare increasing independent quadrature orders and a positive absolute log tolerance.')
        self.orders = tuple(quadrature_orders); self.tolerance = quadrature_log_tolerance
        poles = np.exp(-self.times_ns[:, None]/np.asarray(POLE_TAUS_NS))
        pre_poles = poles[self.pre]
        determinant = float(np.linalg.det(pre_poles))
        if not math.isfinite(determinant) or determinant == 0.:
            raise ValueError('The two pre-signal pole states must have a finite full-rank basis.')
        self.basis = np.linalg.solve(pre_poles.T, poles.T).T
        self.basis[self.pre] = np.eye(2)
        self.contract = {'pre_signal_indices': self.pre.tolist(), 'pre_signal_times_ns': self.times_ns[self.pre].tolist(),
            'onset_support_ns': support.tolist(), 'pole_taus_ns': list(POLE_TAUS_NS),
            'amplitude_measure': 'Flat Lebesgue measure on both homogeneous pole amplitudes at trigger time zero; the same measure in numerator and denominator.',
            'pre_mean_coordinate_denominator_V2': digital._LSB_V**2,
            'pole_amplitude_denominator_V2': digital._LSB_V**2/abs(determinant),
            'pre_pole_basis_determinant': determinant,
            'noise_sigma_V': kernel.SIGMA_V, 'lsb_V': digital._LSB_V,
            'conditional_integral': 'Integral over both pre-sample means of all exact-bin masses, divided by LSB^2; the two pre codes are conditioned, not counted again as predicted observations.',
            'scope': 'Conditional isolated-history ADC window given two pre codes. Both electronics pole states are integrated. Ongoing unmodeled prehistory current is excluded; no quiet-start assumption or full-selector normalizer.'}

    def log_likelihood(self, signal_mean_V):
        signal = np.asarray(signal_mean_V, dtype=float)
        if signal.shape != self.codes.shape or not np.isfinite(signal).all():
            raise ValueError('Supply finite unquantized all34 signal means at every original window time.')
        if np.any(signal[:, self.pre] != 0.):
            raise ValueError('Every supported signal mean must be exactly zero at the fixed strictly pre-signal samples.')
        channels = []; cache = {}
        for index in range(34):
            key = (self.codes[index].tobytes(), signal[index].tobytes())
            if key not in cache:
                cache[key] = _channel_integral(self.codes[index], signal[index], self.basis, self.orders, self.tolerance)
            channels.append({'contact_id': index+1, **cache[key]})
        known = all(row['status'] == 'completed' for row in channels)
        values = [row.get('log_probability') if row['status'] == 'completed' else None for row in channels]
        return {'kind': KIND, 'status': 'completed' if known else 'unknown_quadrature',
            'log_probability': math.fsum(values) if known else None,
            'per_contact_log_probability': values, 'conditioning': self.contract,
            'sample_codes': int(self.codes.size), 'conditioned_codes': int(34*len(self.pre)),
            'predicted_codes': int(self.codes.size-34*len(self.pre)),
            'quadrature': {'method': 'Mode-centered Gaussian importance Gauss-Hermite product over the full two-dimensional real plane; exact ADC-bin target.',
                           'absolute_log_tolerance_per_contact': self.tolerance,
                           'sum_absolute_log_changes': math.fsum(row['absolute_log_change'] for row in channels) if known else None,
                           'diagnostic_scope': 'Agreement of independent quadrature orders is a numerical convergence diagnostic, not a rigorous error bound.',
                           'channels': channels},
            'unknown_probability_bounds': None if known else [0., 1.],
            'identity': {'codes_sha256': storage.sha(np.asarray(self.codes, dtype='<i4', order='C')),
                         'sample_times_ns_sha256': storage.sha(np.asarray(self.times_ns, dtype='<f8')),
                         'signal_mean_sha256': storage.sha(np.asarray(signal, dtype='<f8', order='C')),
                         'digital_profile_sha256': digital.PROFILE_SHA256,
                         'window_helper_sha256': W.sha(Path(__file__)),
                         'exact_bin_helper_sha256': W.sha(Path(kernel.__file__))}}


def prepare_window(codes, times_ns, onset_support_ns=(-40., 20.), **kwargs):
    return ConditionalWindow(codes, times_ns, onset_support_ns, **kwargs)


def window_log_likelihood(codes, signal_mean_V, times_ns, **kwargs):
    return prepare_window(codes, times_ns, **kwargs).log_likelihood(signal_mean_V)
