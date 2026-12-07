"""Normalized numerical q(original first atom, terminal deposit | positions,time).

The caller supplies the real full34 whitened two-site per-keV native columns
and observed-minus-baseline vector at one fixed geometry/clock. Their full-rank
Gaussian linear fit defines a two-dimensional Student-t NUMERICAL shape, not
an exact ADC likelihood, physical energy prior or posterior covariance.

Let b_j=p_j/fsum(all original p), B=(0,incident_keV), and
I_j=(0,min(incident_keV,Eout_j)). The guided atom score is
p_j*t_marginal(Efirst_j)*Pr_t(Esecond in I_j | Efirst_j). Its normalized joint
is mixed with epsilon*b_j*Uniform(B). Empty I_j has guided mass zero while
the complete original atom remains in the positive baseline. No physical p is
rewritten or multiplied into the target again. The measure is original-atom
counting times dEsecond (keV); a spatial/time density must be supplied separately.

Student-t shape/conditional conventions follow the existing normalized t
kernel. Scalar CDF/SF and inverse functions use SciPy, with reflected positive
tails and log/expm1 interval differences as in the existing ADC interval code:
https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.t.html
https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.multivariate_t.html
Unresolved CDFs, lost positive CDF intervals or quantile roundoff remain unknown;
no clipping, ridge, pseudoinverse, jitter, discarded atom or redraw is supplied.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

KIND = 'gegi_native_linear_complete_atom_terminal_energy_guide_v1'
AVAILABLE = 'available_normalized_joint_atom_energy_guide'
IDENTITY_FIELDS = ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')
POSITION_TIME_ORDER = ('vertex_0_x_mm', 'vertex_0_y_mm', 'vertex_0_z_mm',
    'vertex_1_x_mm', 'vertex_1_y_mm', 'vertex_1_z_mm', 'first_interaction_onset_ns')
SCOPE = ('A numerical joint categorical/continuous energy proposal at one declared physical '
    'ordered two-vertex geometry and first-onset clock. Native linear energy columns and the '
    'existing nominal projected-Gaussian metric guide sampling only. Original physical '
    'atom identities/masses and the exact ADC/physics target are unchanged. The positive '
    'baseline covers every original positive-mass atom over (0,incident_keV), including '
    'atoms with an empty guided interval; this does not declare their physical target zero. '
    'No position/time, line, N/order, source or decay prior, fitted source uncertainty, '
    'scientific convergence, or variance-improvement claim is supplied.')


class EnergyGuideUnavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:raise EnergyGuideUnavailable(message)


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _positive(value):
    return _finite(value) and value > 0.


def _logsum(values):
    from scipy.special import logsumexp
    values = [value for value in values if value is not None]
    return None if not values else float(logsumexp(values))


def _tlogpdf(value, mean, scale_squared, df):
    from gegi_latent_history_proposal import student_t_logpdf
    return float(student_t_logpdf([value], [mean], [[scale_squared]], df))


def _interval(df, mean, scale_squared, upper):
    """Finite positive interval mass; no finite endpoint is treated as infinity."""
    from scipy.stats import t
    scale = math.sqrt(scale_squared); a = -mean/scale; b = (upper-mean)/scale
    _need(_finite(a) and _finite(b) and a < b, 'The positive conditional t interval is not numerically representable.')
    reflected = a > 0.
    low = float(t.logsf(b, df)) if reflected else float(t.logcdf(a, df))
    high = float(t.logsf(a, df)) if reflected else float(t.logcdf(b, df))
    _need(_finite(low) and _finite(high) and low < high <= 0.,
        'A finite Student-t CDF interval is unresolved; do not assign zero, trim its atom or repair a tail.')
    logmass = high+math.log(-math.expm1(low-high))
    _need(_finite(logmass) and logmass <= 0., 'The conditional t interval has no finite positive log mass.')
    return logmass, {'standardized_lower': a, 'standardized_upper': b,
        'method': 'survival_reflection' if reflected else 'lower_cdf',
        'log_low_tail': low, 'log_high_tail': high,
        'log_interval_mass': logmass, 'upper_keV': upper,
        'rule': 'high+log(-expm1(low-high)); finite unresolved tails are unknown, not zero.'}


def _cdf(probabilities):
    probabilities = np.asarray(probabilities, dtype=float)
    _need(np.isfinite(probabilities).all() and np.all(probabilities >= 0.) and np.any(probabilities > 0.),
        'Retain the complete finite nonnegative categorical probabilities.')
    cumulative = np.cumsum(probabilities); original = cumulative.tolist()
    last = max(index for index, value in enumerate(probabilities) if value > 0.)
    cumulative[last:] = 1.
    previous = np.concatenate(([0.], cumulative[:-1]))
    _need(np.all(cumulative >= previous) and np.all(cumulative <= 1.) and
        all(cumulative[index] > previous[index] for index, value in enumerate(probabilities) if value > 0.) and
        all(cumulative[index] == previous[index] for index, value in enumerate(probabilities) if value == 0.),
        'The Float64 CDF loses a positive complete-atom interval; retain the whole guide as unavailable.')
    return cumulative.tolist(), original


def build_model(y, A, saved_roster, *, df, physical_mass_fraction, identity):
    """Fit numerical two-energy guidance; no native/target/ADC/noise callback.

    y.shape=(34*T,), A.shape=(34*T,2), with identical caller-declared whitening
    and two-pole projection. identity retains target_family (N=2, escape),
    original_trigger_id/sample_index, observed_shape=[34,T], and
    position_time_point=[physical ordered six xyz,first relative onset], plus
    all original native/ADC/basis/roster/clock bindings supplied by the caller.
    saved_roster is the actual complete atom wrapper.result, not a chosen atom.
    df and physical_mass_fraction have no implicit defaults or fitted tuning.
    """
    if not _positive(df) or not _finite(physical_mass_fraction) or not 0. < physical_mass_fraction <= 1.:
        raise ValueError('Explicitly declare finite positive df and 0 < physical_mass_fraction <= 1.')
    roster = saved_roster if type(saved_roster) is dict else {}
    result = {'kind': KIND, 'status': 'unavailable_native_energy_guide', 'reason': None,
        'df': float(df), 'physical_mass_fraction': float(physical_mass_fraction),
        'identity': deepcopy(identity), 'scope': SCOPE, 'atoms': deepcopy(roster.get('full_roster')),
        'source_roster': {key: deepcopy(roster.get(key)) for key in
            ('kind', 'status', 'roster_complete', 'roster_sha256', 'normalization', 'known_zero_support', 'support_evidence')},
        'mean_keV': None, 'gaussian_inverse_curvature_keV2': None, 'student_t_scale_matrix_keV2': None,
        'baseline_support_keV': None, 'guided_atom_log_normalizer': None,
        'categorical_cdf': None, 'new_native': 0, 'new_target_evaluations': 0, 'new_adc_scores': 0,
        'target_physical_mass_unchanged': True, 'position_time_density_included': False}
    try:
        _need(type(saved_roster) is dict, 'The saved complete physical roster is unavailable; retain this slot without fabricating atoms.')
        family = identity['target_family']; point = identity['position_time_point']; shape = identity['observed_shape']
        _need(family['vertex_count'] == 2 and family['branch'] == 'escape' and
            sorted(family['interaction_order']) == [0, 1] and _positive(family['incident_keV']) and
            len(point) == 7 and all(_finite(value) for value in point) and
            len(shape) == 2 and shape[0] == 34 and type(shape[1]) is int and shape[1] > 0,
            'This numerical guide supports one explicitly declared N2/escape family and the complete physical-order position/time/ADC layout.')
        incident = family['incident_keV']; result['baseline_support_keV'] = [0., incident]
        if saved_roster.get('status') == 'known_zero_cemetery' and saved_roster.get('known_zero_support') is True:
            _need(saved_roster.get('zero_target_cemetery') is True and saved_roster.get('selected_identity') is None and
                type(saved_roster.get('support_evidence')) is dict and bool(saved_roster['support_evidence']),
                'Only the authenticated complete-family zero proof can bypass energy guidance, never a selected-atom zero.')
            result.update(status='not_required_proved_all_atom_zero', reason='The bound complete-family zero proof needs no energy proposal; no physical atom or zero waveform is invented.')
            return result
        original = saved_roster.get('full_roster')
        _need(saved_roster.get('roster_complete') is True and type(original) is list and bool(original),
            'The complete original empirical roster is unavailable; no subset or selected-atom substitute is permitted.')
        _need(saved_roster['incident_keV'] == incident and saved_roster['source_mm'] == family['source_mm'] and
            saved_roster['vertex_count'] == 2 and np.array_equal(np.asarray(saved_roster['vertices_mm']), np.asarray(point[:6]).reshape(2, 3)),
            'Use the actual complete roster at this same source/line/physical geometry, not a static energy table or guide atom.')
        atoms = []; identities = set()
        for index, atom in enumerate(original):
            key = tuple(atom['identity'][name] for name in IDENTITY_FIELDS)
            _need(atom['atom_index'] == index and key not in identities and atom['identity']['incident_keV'] == incident and
                _finite(atom['conditional_atom_mass']) and atom['conditional_atom_mass'] >= 0. and
                _finite(atom['first_deposit_keV']) and _finite(atom['intermediate_keV']) and
                atom['intermediate_keV'] == incident-atom['first_deposit_keV'],
                'Preserve every original atom/index/physical p and its exact first/intermediate energy ledger, including zero-mass atoms.')
            identities.add(key)
            atoms.append({name: deepcopy(atom[name]) for name in
                ('atom_index', 'identity', 'conditional_atom_mass', 'first_deposit_keV', 'intermediate_keV')})
        result['atoms'] = atoms
        total = math.fsum(atom['conditional_atom_mass'] for atom in atoms)
        _need(_positive(total), 'A complete nonpositive/nonfinite physical mass sum is not a proved all-atom zero target.')
        vector = np.asarray(y, dtype=float); columns = np.asarray(A, dtype=float)
        _need(vector.shape == (34*shape[1],) and columns.shape == (len(vector), 2) and
            np.isfinite(vector).all() and np.isfinite(columns).all(),
            'Use all original full34 whitened observed rows and the two true same-clock per-keV native columns.')
        from gegi_conditional_proposal_metric import _covariance
        covariance, diagnostic = _covariance(columns, np.ones(2))
        result['linear_fit'] = {'method': 'full-rank scaled-SVD inverse curvature and thin-QR least-squares mean',
            'rank_diagnostics': diagnostic, 'observed_rows': len(vector), 'energy_columns': 2,
            'residual_definition': 'A @ [Efirst,Esecond] - y in the exact caller-declared nominal Gaussian metric.'}
        _need(covariance is not None and diagnostic['rank'] == 2 and np.isfinite(covariance).all(),
            'The true two-site energy columns are not full rank; no ridge, pseudoinverse, jitter or fallback is used.')
        np.linalg.cholesky(covariance)
        q, r = np.linalg.qr(columns, mode='reduced'); mean = np.linalg.solve(r, q.T@vector)
        _need(mean.shape == (2,) and np.isfinite(mean).all(), 'The unconstrained two-energy numerical fit is not finite.')
        c11 = float(covariance[0, 0]); c21 = float(covariance[1, 0]); c22 = float(covariance[1, 1])
        schur = c22-c21*c21/c11
        _need(_positive(c11) and _positive(schur), 'The original t conditional scale is not positive without numerical repair.')
        result.update(mean_keV=mean.tolist(), gaussian_inverse_curvature_keV2=covariance.tolist(),
            student_t_scale_matrix_keV2=covariance.tolist(),
            scale_definition='The full-rank Gaussian inverse curvature is the bivariate t shape, with no df-dependent covariance conversion or extra scale multiplier.',
            position_time_parameter_order=list(POSITION_TIME_ORDER), physical_mass_sum=total,
            helper_contract={'inverse_curvature': 'gegi_conditional_proposal_metric._covariance',
                'normalized_t_density': 'gegi_latent_history_proposal.student_t_logpdf',
                'cdf_and_inverse': 'scipy.stats.t.logcdf/logsf/ppf/isf', 'logsum': 'scipy.special.logsumexp'})
        logtotal = math.log(total); scores = []
        for atom in atoms:
            mass = atom['conditional_atom_mass']; energy = atom['first_deposit_keV']; delta = energy-float(mean[0])
            conditional_mean = float(mean[1])+c21/c11*delta
            conditional_scale = schur*(float(df)+delta*delta/c11)/(float(df)+1.)
            _need(_finite(conditional_mean) and _positive(conditional_scale), 'An original atom has an unrepresentable conditional t energy law.')
            upper = min(atom['intermediate_keV'], incident)
            atom.update(baseline_atom_mass=mass/total,
                log_baseline_atom_mass=math.log(mass)-logtotal if mass > 0. else None,
                conditional_df=float(df)+1., conditional_mean_keV=conditional_mean,
                conditional_scale_squared_keV2=conditional_scale, guided_support_keV=[0., upper],
                log_marginal_first_energy_density=None, log_guided_interval_mass=None,
                guided_interval_evidence=None, guided_interval_status='empty_interval' if upper <= 0. else 'positive_interval',
                log_guided_atom_score=None, guided_atom_mass=0., log_guided_atom_mass=None)
            _need(mass == 0. or _positive(atom['baseline_atom_mass']), 'A positive original baseline atom mass underflows; retain the whole model as unavailable.')
            if mass > 0. and upper > 0.:
                marginal = _tlogpdf(energy, float(mean[0]), c11, float(df))
                logmass, evidence = _interval(atom['conditional_df'], conditional_mean, conditional_scale, upper)
                score = math.log(mass)+marginal+logmass
                _need(_finite(marginal) and _finite(score), 'An original positive guided atom score is not representable.')
                atom.update(log_marginal_first_energy_density=marginal, log_guided_interval_mass=logmass,
                    guided_interval_evidence=evidence, log_guided_atom_score=score)
                scores.append(score)
        _need(bool(scores), 'All guided intervals have zero mass. The declared guided distribution is undefined; do not silently change epsilon or remove original atoms.')
        high = max(scores); centered = [atom['log_guided_atom_score']-high for atom in atoms if atom['log_guided_atom_score'] is not None]
        centered_sum = _logsum(centered); lognormalizer = high+centered_sum
        _need(_finite(lognormalizer), 'The complete guided atom normalizer is unrepresentable.')
        epsilon = float(physical_mass_fraction); logeps = math.log(epsilon)
        logguide = None if epsilon == 1. else math.log1p(-epsilon)
        probabilities = []
        for atom in atoms:
            if atom['log_guided_atom_score'] is not None:
                atom['log_guided_atom_mass'] = atom['log_guided_atom_score']-high-centered_sum
                atom['guided_atom_mass'] = math.exp(atom['log_guided_atom_mass'])
            b, g = atom['log_baseline_atom_mass'], atom['log_guided_atom_mass']
            baseline = None if b is None else logeps+b
            guided = None if g is None or logguide is None else logguide+g
            mixture = _logsum([baseline, guided]); probability = 0. if mixture is None else math.exp(mixture)
            _need(atom['conditional_atom_mass'] == 0. or _positive(probability),
                'A complete positive atom loses its full mixture mass; retain unknown instead of trimming it.')
            atom.update(log_baseline_mixture_atom_mass=baseline, log_guided_mixture_atom_mass=guided,
                log_mixture_atom_mass=mixture, mixture_atom_mass=probability)
            if mixture is not None:
                wb = math.exp(baseline-mixture); wg = 0. if guided is None else math.exp(guided-mixture)
                _need(_positive(wb) and (guided is None or _positive(wg)), 'A positive conditional mixture branch underflows; do not remove its density.')
                first = 'baseline' if wb <= wg else 'guided'
                small = wb if first == 'baseline' else wg
                atom.update(first_conditional_branch=first, first_conditional_branch_probability=small,
                    conditional_baseline_probability=wb, conditional_guided_probability=wg)
            probabilities.append(probability)
        cdf, before = _cdf(probabilities)
        import scipy
        result.update(status=AVAILABLE, reason=None, guided_atom_log_normalizer=lognormalizer,
            categorical_cdf=cdf, categorical_cdf_before_endpoint_one=before,
            baseline_atom_mass_sum=math.fsum(atom['baseline_atom_mass'] for atom in atoms),
            guided_atom_mass_sum=math.fsum(atom['guided_atom_mass'] for atom in atoms),
            mixture_atom_mass_sum=math.fsum(probabilities), numpy_version=np.__version__, scipy_version=scipy.__version__,
            sampling_order='full mixture atom marginal, conditional numerical branch given that atom, terminal energy',
            joint_density='epsilon*(p_j/S)/incident + (1-epsilon)*g_j*t_cond(E2|Efirst_j)/Z_j on its guided interval; no position/time factor or target reweighting is inserted.')
    except (EnergyGuideUnavailable, KeyError, TypeError, ValueError, OverflowError, FloatingPointError, np.linalg.LinAlgError) as error:
        result.update(status='unavailable_native_energy_guide', reason=str(error))
    return result


def logq(model, atom_index, last_deposit_keV):
    """Normalized full joint counting-times-keV density; outside support is -inf."""
    _need(model.get('kind') == KIND and model.get('status') == AVAILABLE, 'Use the available complete normalized native-energy guide.')
    _need(type(atom_index) is int and 0 <= atom_index < len(model['atoms']) and _finite(last_deposit_keV),
        'Evaluate a retained original atom index and finite terminal energy.')
    atom = model['atoms'][atom_index]; energy = last_deposit_keV; upper = model['baseline_support_keV'][1]
    if not 0. < energy < upper:return -math.inf
    baseline = atom['log_baseline_mixture_atom_mass']
    baseline = None if baseline is None else baseline-math.log(upper)
    guided = atom['log_guided_mixture_atom_mass']
    if guided is not None and 0. < energy < atom['guided_support_keV'][1]:
        guided += _tlogpdf(energy, atom['conditional_mean_keV'], atom['conditional_scale_squared_keV2'], atom['conditional_df'])-atom['log_guided_interval_mass']
        _need(_finite(guided), 'The positive guided joint log density is not representable.')
    else:guided = None
    value = _logsum([baseline, guided])
    return -math.inf if value is None else value


def _quantile(atom, uniform):
    from scipy.stats import t
    evidence = atom['guided_interval_evidence']; high = evidence['log_high_tail']; low = evidence['log_low_tail']
    if evidence['method'] == 'survival_reflection':
        logprobability = _logsum([math.log1p(-uniform)+high, math.log(uniform)+low])
        probability = math.exp(logprobability); standardized = float(t.isf(probability, atom['conditional_df']))
    else:
        logprobability = _logsum([math.log1p(-uniform)+low, math.log(uniform)+high])
        probability = math.exp(logprobability); standardized = float(t.ppf(probability, atom['conditional_df']))
    _need(0. < probability < 1. and _finite(standardized), 'The original truncated-t quantile is not representable; retain this draw without clipping or redraw.')
    energy = atom['conditional_mean_keV']+math.sqrt(atom['conditional_scale_squared_keV2'])*standardized
    _need(_finite(energy) and 0. < energy < atom['guided_support_keV'][1], 'Truncated-t reconstruction leaves the open support; retain numerical unknown without clipping.')
    return energy, {'cdf_method': evidence['method'], 'log_inverse_tail_probability': logprobability,
        'inverse_tail_probability': probability, 'standardized_quantile': standardized}


def draw(model, rng, *, sample_index, seed):
    """Use one caller-owned PCG64 stream, always consuming three open-unit draws.

    An unavailable model or numerical failure retains its original index/raw
    uniforms/RNG states as unknown, never as zero or a replacement draw. The
    returned conditional joint logq excludes the separately required q7(x7).
    """
    if (type(sample_index) is not int or sample_index < 0 or type(seed) is not int or not 0 <= seed < 2**64 or
        not isinstance(rng, np.random.Generator) or type(rng.bit_generator).__name__ != 'PCG64'):
        raise ValueError('Keep the declared original index/uint64 seed and one explicit caller-owned PCG64 stream.')
    from gegi_event_store import encoded, sha
    before = deepcopy(rng.bit_generator.state); integers = rng.integers(1, 2**53, size=3, dtype=np.int64)
    uniforms = [int(value)/2**53 for value in integers]
    result = {'kind': KIND+'_draw', 'status': 'unknown_native_energy_draw', 'sample_index': sample_index, 'seed': seed,
        'model_sha256': sha(encoded(model)), 'selected_atom_index': None, 'selected_atom_identity': None,
        'last_deposit_keV': None, 'free_vector': None, 'logq_joint_atom_energy': None,
        'q_is_negative_infinity': False, 'reason': None, 'numerical_branch': None,
        'raw_draw': {'open_unit_integers': [int(value) for value in integers], 'open_unit_denominator': 2**53,
            'uniform_order': ['atom', 'conditional_branch', 'terminal_energy'], 'uniforms': uniforms,
            'rng_before': before, 'rng_after': deepcopy(rng.bit_generator.state),
            'rng_algorithm': 'PCG64', 'numpy_version': np.__version__}}
    try:
        _need(model.get('kind') == KIND and model.get('status') == AVAILABLE, 'The complete native-energy model is unavailable; retain this original draw as unknown.')
        index = int(np.searchsorted(np.asarray(model['categorical_cdf']), uniforms[0], side='right'))
        _need(index < len(model['atoms']), 'The complete atom CDF has no original interval for this uniform.')
        atom = model['atoms'][index]
        _need(atom['mixture_atom_mass'] > 0., 'The original atom uniform reaches no positive full-mixture mass.')
        first = atom['first_conditional_branch']
        branch = first if uniforms[1] < atom['first_conditional_branch_probability'] else ('guided' if first == 'baseline' else 'baseline')
        result.update(selected_atom_index=index, selected_atom_identity=deepcopy(atom['identity']),
            original_physical_atom_mass=atom['conditional_atom_mass'], numerical_branch=branch,
            log_mixture_atom_mass=atom['log_mixture_atom_mass'])
        if branch == 'baseline':
            energy = uniforms[2]*model['baseline_support_keV'][1]
            _need(_finite(energy) and 0. < energy < model['baseline_support_keV'][1], 'The original uniform energy is not representable on its open support.')
        else:
            energy, details = _quantile(atom, uniforms[2]); result['raw_draw']['quantile'] = details
        density = logq(model, index, energy)
        _need(_finite(density), 'The sampled joint mixture density is not finite; retain unknown without a replacement draw.')
        point = model['identity']['position_time_point']
        result.update(status='sampled_normalized_joint_atom_energy', last_deposit_keV=energy,
            free_vector=deepcopy(point[:6])+[energy, point[6]], logq_joint_atom_energy=density,
            conditional_measure='original atom counting times dEsecond (keV)', reason=None)
    except (EnergyGuideUnavailable, KeyError, TypeError, ValueError, OverflowError, FloatingPointError) as error:
        result['reason'] = str(error)
    return result


def sample(model, draw_count, seed):
    """Explicit fixed-count convenience; no ceiling, rejected subset or redraw."""
    if type(draw_count) is not int or draw_count <= 0 or type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('Declare the positive original count and uint64 seed explicitly.')
    rng = np.random.Generator(np.random.PCG64(seed))
    return {'kind': KIND+'_samples', 'declared_draw_count': draw_count, 'retained_draw_count': draw_count,
        'seed': seed, 'samples': [draw(model, rng, sample_index=index, seed=seed) for index in range(draw_count)],
        'scope': SCOPE}
