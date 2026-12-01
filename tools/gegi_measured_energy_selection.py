"""Match measured two-site energy cuts to the existing Gaussian response.

The existing photon likelihood uses independent Gaussian errors for the two
observed energies. Selection is on those observations, not on deposited truth.
The sum-conditioned one-dimensional integral below integrates exactly that
measurement model. It does not model strip topology, triggering or ADC cuts.
"""

from dataclasses import dataclass
import math
from pathlib import Path

import numpy as np
from numpy.polynomial.legendre import leggauss
from scipy.special import ndtr

import scenario_workflow as W


KIND = 'gegi_measured_two_site_energy_selection_v1'
TAIL_SIGMA = 10.
ABSORPTION = 'selection_absorption_acceptance'
ESCAPE = 'selection_escape_acceptance'


def normal_interval(low, high):
    """Stable standard-normal probability, including intervals in either tail."""
    low, high = np.broadcast_arrays(np.asarray(low, float), np.asarray(high, float))
    result = np.where(low > 0., ndtr(-low)-ndtr(-high), ndtr(high)-ndtr(low))
    return np.where(high > low, result, 0.)


@dataclass(frozen=True)
class EnergySelection:
    minimum_site_keV: float | None = None
    sum_window_keV: tuple[float, float] | None = None
    quadrature_order: int = 64

    def __post_init__(self):
        if self.minimum_site_keV is not None and not math.isfinite(self.minimum_site_keV):
            raise ValueError('The minimum measured site energy must be finite, or null.')
        if self.sum_window_keV is not None:
            if (len(self.sum_window_keV) != 2 or not all(map(math.isfinite, self.sum_window_keV))
                    or self.sum_window_keV[0] >= self.sum_window_keV[1]):
                raise ValueError('Use two increasing finite measured total-energy bounds in keV.')
        if type(self.quadrature_order) is not int or self.quadrature_order < 2:
            raise ValueError('Use an integer Gaussian integration order of at least two.')

    def contains(self, first_keV, second_keV):
        first, second = np.broadcast_arrays(np.asarray(first_keV, float), np.asarray(second_keV, float))
        if not np.isfinite(first).all() or not np.isfinite(second).all():
            raise ValueError('Supply finite measured site energies in keV.')
        selected = np.ones(first.shape, dtype=bool)
        if self.minimum_site_keV is not None:
            selected &= (first >= self.minimum_site_keV) & (second >= self.minimum_site_keV)
        if self.sum_window_keV is not None:
            low, high = self.sum_window_keV
            selected &= (first+second >= low) & (first+second <= high)
        return selected

    def probability(self, first_mean_keV, second_mean_keV, sigma_first_keV, sigma_second_keV):
        """Probability of the declared selection under two independent errors."""
        first, second = np.broadcast_arrays(np.asarray(first_mean_keV, float), np.asarray(second_mean_keV, float))
        s1, s2 = float(sigma_first_keV), float(sigma_second_keV)
        if (not np.isfinite(first).all() or not np.isfinite(second).all()
                or not all(math.isfinite(s) and s > 0. for s in (s1, s2))):
            raise ValueError('Use finite true-energy means and positive Gaussian sigmas in keV.')
        threshold = self.minimum_site_keV
        if self.sum_window_keV is None:
            return (np.ones(first.shape) if threshold is None else
                    ndtr((first-threshold)/s1)*ndtr((second-threshold)/s2))
        low, high = self.sum_window_keV
        total_sigma = math.hypot(s1, s2)
        mean = first+second
        if threshold is None:
            return normal_interval((low-mean)/total_sigma, (high-mean)/total_sigma)
        # Given the measured sum S, the first energy has conditional mean
        # mu1+s1^2/(s1^2+s2^2)*(S-mu1-mu2), variance s1^2*s2^2/(s1^2+s2^2).
        # Both sites exceed t exactly when t <= E1 <= S-t.
        low = max(low, 2*threshold)
        if low >= high:
            return np.zeros(first.shape)
        a = np.maximum((low-mean)/total_sigma, -TAIL_SIGMA)
        b = np.minimum((high-mean)/total_sigma, TAIL_SIGMA)
        width = np.maximum(b-a, 0.)
        nodes, weights = leggauss(self.quadrature_order)
        z = a[..., None]+width[..., None]*(nodes+1.)/2.
        measured_sum = mean[..., None]+total_sigma*z
        conditional_mean = first[..., None]+s1*s1/total_sigma*z
        conditional_sigma = s1*s2/total_sigma
        inside = normal_interval((threshold-conditional_mean)/conditional_sigma,
                                 (measured_sum-threshold-conditional_mean)/conditional_sigma)
        integrand = np.exp(-z*z/2.)/math.sqrt(2*math.pi)*inside
        return width/2.*np.sum(integrand*weights, axis=-1)

    def describe(self):
        return dict(kind=KIND, minimum_site_keV=self.minimum_site_keV,
            sum_window_keV=list(self.sum_window_keV) if self.sum_window_keV is not None else None,
            quadrature_order=self.quadrature_order,
            measurement_model='The same two independent Gaussian site-energy observations as the photon numerator.',
            omitted_absolute_gaussian_tail_probability_bound=float(2*ndtr(-TAIL_SIGMA)),
            scope='Measured site thresholds and total-energy window only; no trigger, strip-topology or ADC-quality efficiency.')


def prepare_streams(kernel, energies, powers, seeds, coefficients, selection, sigma_first_keV, sigma_second_keV):
    """Cache energy-selection probabilities beside the existing shared draws."""
    import gegi_cached_empirical_normalization as normalization
    if selection is None:
        return normalization.prepare_streams(kernel, energies, powers, seeds, coefficients)
    empirical = normalization.empirical
    rate_at, outgoing_total = empirical.ideal_shared.ideal.bank.trial.rate_functions(coefficients)
    support = min(coefficients), max(coefficients)
    result = []
    for seed in seeds:
        draws = empirical.sobol_draws(seed, powers[-1])
        factors = {}
        for incident in energies:
            value, trace = empirical.empirical_factors(draws, kernel, incident, rate_at, outgoing_total, support)
            intermediate, outgoing = trace['intermediate_keV'], trace['second_outgoing_keV']
            value[ABSORPTION] = selection.probability(incident-intermediate, intermediate,
                                                    sigma_first_keV, sigma_second_keV)
            value[ESCAPE] = selection.probability(incident-intermediate, intermediate-outgoing,
                                                sigma_first_keV, sigma_second_keV)
            factors[incident] = value
        result.append((seed, draws, factors))
    return result


def selected_weights(weights, factors):
    """Keep the first-interaction and unknown columns; select only known branches."""
    if ABSORPTION not in factors:
        return weights
    result = weights.copy()
    result[:, 1] *= factors[ABSORPTION]
    result[:, 2] *= factors[ESCAPE]
    return result


def add_arguments(parser):
    parser.add_argument('--energy-selection', type=Path,
                        help='JSON defining measured site-energy minimum and/or total-energy window in keV.')


def from_args(args):
    path = getattr(args, 'energy_selection', None)
    if path is None:
        return None
    data = W.read(path)
    W.require(data.get('kind') == KIND, 'Use a declared measured two-site energy-selection recipe.')
    window = data.get('sum_window_keV')
    return EnergySelection(data.get('minimum_site_keV'), tuple(window) if window is not None else None,
                           data.get('quadrature_order', 64))
