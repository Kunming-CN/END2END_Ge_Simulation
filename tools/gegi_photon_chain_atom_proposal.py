"""Complete-current-original-atom counting coordinates for chain importance q.

The unchanged empirical anchor helper supplies every current original identity
and physical mass p_j(x), including zero-mass and duplicate-energy identities.
This numerical proposal normalizes the COMPLETE table: S=fsum(all p), q_j=p_j/S.
The original physical p_j is never changed; target.evaluate still supplies rho_j
with that original mass.  The joint proposal is q_cont(x)*q_j against dx times
original-atom counting measure.  No extra physical atom factor is multiplied,
removed or counted twice.  In exact unit-mass arithmetic q_j equals p_j.

Positive q underflow or loss of a positive Float64 CDF interval makes the whole
conditional draw unknown, without trimming the roster, choosing a neighbor or
redrawing.  Proven empty physical support alone has a distinct target-zero
cemetery with unit proposal mass and no invented physical atom.  Missing support
is unknown.  This core selects no source/line/N/order/branch and calls no target,
native, ADC, noise, fitting or independent RNG/seed machinery.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math

import numpy as np

KIND = 'gegi_complete_original_empirical_atom_proposal_v1'
GUIDED_KIND = 'gegi_complete_original_empirical_guided_atom_proposal_v1'
POLICY = 'complete_current_original_empirical_atoms'
SAMPLED = 'sampled_complete_original_atom'
CEMETERY = 'known_zero_cemetery'
UNKNOWN = 'unknown_conditional_atoms'
IDENTITY_FIELDS = ('incident_keV', 'angular_bin_index', 'residual_index', 'residual_value')
SCOPE = ('One complete current conditional empirical-atom proposal at the explicit '
    'source/line/ordered continuous geometry. Original identities, physical masses, '
    'zero entries and denominator slots remain. This is a complete-atom counting '
    'policy for this chain submeasure, not a source/line/N mixture, complete decay, '
    'cascade, event-independence model, posterior or convergence claim. The old '
    'fixed-atom target path is unchanged.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _uniform(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0. <= value < 1.:
        raise ValueError('Provide the original finite uniform coordinate in [0,1); this core does not draw or repair it')
    return value


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _base(uniform):
    return {'kind': KIND, 'policy': POLICY, 'atom_policy': 'complete_atoms', 'status': UNKNOWN, 'uniform': _uniform(uniform),
        'selected_identity': None, 'selected_atom_index': None, 'selected_physical_mass': None,
        'selected_q_atom_mass': None, 'q_atom': None, 'logq_atom': None,
        'q_atom_is_negative_infinity': False, 'full_roster': [], 'roster_complete': False,
        'roster_sha256': None, 'normalization': None, 'cdf': None, 'cdf_before_endpoint_one': None,
        'zero_target_cemetery': False, 'known_zero_support': False,
        'target_support_status': 'unknown_conditional_atom_support', 'support_evidence': None,
        'randomness_contract': 'Exactly the caller-provided uniform; no RNG/seed state is created, advanced or retried here.',
        'counting_coordinate': 'Original (incident_keV, angular_bin_index, residual_index, residual_value), not a global energy ID or a fixed current ordinal.',
        'scope': SCOPE}


def known_zero_cemetery(uniform, *, reason, evidence):
    """Represent an already PROVED target-zero region without a physical atom.

    The caller must supply the actual geometry/physical-zero admission evidence.
    This is not an empty-table fallback, missing-identity rule or unknown-support
    conversion.  The caller keeps the original continuous draw/index/denominator.
    """
    if type(reason) is not str or not reason or type(evidence) is not dict or not evidence:
        raise ValueError('A target-zero cemetery needs its explicit reason and actual saved admission evidence')
    result = _base(uniform)
    result.update(status=CEMETERY, q_atom=1., selected_q_atom_mass=1., logq_atom=0.,
        zero_target_cemetery=True, known_zero_support=True, target_support_status='known_physical_zero',
        support_evidence=deepcopy(evidence), reason=reason,
        cemetery_contract='Unit numerical proposal mass on a distinct target-zero cemetery; selected_identity/index remain null and no physical atom is created.')
    return result


def draw_atom(kernel, incident_keV, source_mm, vertices_mm, uniform):
    """Resolve the full current roster and select once with the supplied u.

    Only the first two ordered vertices define the existing first-scatter table;
    all supplied vertices are retained.  Geometry outside Ge may be admitted by
    the caller with known_zero_cemetery before this call.  Without that proof,
    unavailable/degenerate geometry or empirical support remains unknown.

    Return selected_identity, selected_atom_index, selected_physical_mass,
    q_atom/selected_q_atom_mass/logq_atom, full_roster, S/CDF evidence and status.
    No physical target is evaluated; the caller passes the selected ORIGINAL
    identity to the unchanged target.evaluate, and uses logq_cont+logq_atom.
    """
    from gegi_empirical_atom_anchors import atom_anchors

    result = _base(uniform)
    source = np.asarray(source_mm, dtype=float); points = np.asarray(vertices_mm, dtype=float)
    if (type(incident_keV) not in (int, float) or not math.isfinite(incident_keV) or incident_keV <= 0. or
        source.shape != (3,) or points.ndim != 2 or points.shape[1] != 3 or len(points) < 2 or
        not np.isfinite(source).all() or not np.isfinite(points).all()):
        raise ValueError('Use the declared positive line, finite source and at least two complete ordered vertices')
    result.update(incident_keV=incident_keV, source_mm=source.tolist(), vertices_mm=points.tolist(),
        vertex_count=len(points), roster_vertex_indices=[0, 1])
    try:
        table = atom_anchors(kernel, incident_keV, source, points[0], points[1])
        result['support_evidence'] = {'empirical_status': table['status'], 'cosine': table['cosine'],
            'angular_density_per_sr': table['angular_density_per_sr']}
        if table['status'] == 'zero_empirical_angular_density' and table['angular_density_per_sr'] == 0.:
            zero = known_zero_cemetery(uniform, reason='zero_empirical_angular_density', evidence=result['support_evidence'])
            zero.update(incident_keV=incident_keV, source_mm=source.tolist(), vertices_mm=points.tolist(),
                vertex_count=len(points), roster_vertex_indices=[0, 1], roster_evaluated=True)
            return zero
        _need(table['status'] == 'empirical_conditional_nodes' and
            type(table['angular_density_per_sr']) in (int, float) and
            math.isfinite(table['angular_density_per_sr']) and table['angular_density_per_sr'] > 0. and
            bool(table['anchors']), 'No valid complete conditional empirical roster is available')
        identities = set()
        for index, atom in enumerate(table['anchors']):
            identity = {key: atom[key] for key in IDENTITY_FIELDS}
            mass = atom['conditional_atom_mass']; energy = atom['first_energy_keV']
            _need(identity['incident_keV'] == incident_keV and
                type(identity['angular_bin_index']) is int and identity['angular_bin_index'] >= 0 and
                type(identity['residual_index']) is int and identity['residual_index'] >= 0 and
                type(identity['residual_value']) in (int, float) and math.isfinite(identity['residual_value']) and
                -1. <= identity['residual_value'] <= 1. and
                type(mass) in (int, float) and math.isfinite(mass) and mass >= 0. and
                type(energy) in (int, float) and math.isfinite(energy),
                'The original roster has an invalid identity, physical mass or energy')
            key = tuple(identity[key] for key in IDENTITY_FIELDS)
            _need(key not in identities, 'The full original roster has a duplicate original counting identity')
            identities.add(key)
            result['full_roster'].append({'atom_index': index, 'identity': identity,
                'conditional_atom_mass': mass, 'first_deposit_keV': energy,
                'intermediate_keV': incident_keV-energy,
                'energy_rule': 'Unchanged anchor first deposit; intermediate is its floating-point incident-minus-deposit bookkeeping, not a substitute target evaluation.',
                'q_atom_mass': None, 'logq_atom': None, 'q_atom_is_negative_infinity': False})
        result['roster_complete'] = True
        masses = [row['conditional_atom_mass'] for row in result['full_roster']]
        total = math.fsum(masses)
        result['normalization'] = {'physical_mass_sum': total, 'physical_unit_mass_residual': total-1.,
            'rule': 'q_j=p_j/S using the full original S=math.fsum(all p); original physical p_j is unchanged.',
            'original_atom_count': len(masses), 'zero_physical_mass_count': sum(mass == 0. for mass in masses),
            'positive_physical_mass_count': sum(mass > 0. for mass in masses),
            'physical_masses_modified': False, 'subset_or_truncation_normalization': False}
        _need(math.isfinite(total) and total > 0.,
            'A nonpositive/nonfinite conditional mass sum without proved physical-zero support is unknown')
        log_total = math.log(total); probabilities = []
        for row in result['full_roster']:
            mass = row['conditional_atom_mass']; probability = mass/total
            row.update(q_atom_mass=probability, logq_atom=math.log(mass)-log_total if mass > 0. else None,
                q_atom_is_negative_infinity=mass == 0.)
            probabilities.append(probability)
        result['normalization']['proposal_mass_sum'] = math.fsum(probabilities)
        result['roster_sha256'] = _digest(result['full_roster'])
        lost = [index for index, (mass, probability) in enumerate(zip(masses, probabilities, strict=True))
            if mass > 0. and (not math.isfinite(probability) or probability <= 0.)]
        result['normalization']['positive_q_underflow_indices'] = lost
        _need(not lost, 'Positive original mass underflowed in full-table q normalization; the complete conditional draw is unknown')
        cumulative = np.cumsum(probabilities)
        result['cdf_before_endpoint_one'] = cumulative.tolist()
        last_positive = max(index for index, probability in enumerate(probabilities) if probability > 0.)
        # Only the final positive interval closes at one; trailing zero atoms
        # remain a plateau and never acquire an invented tail probability.
        cumulative[last_positive:] = 1.
        result['cdf'] = cumulative.tolist()
        intervals = np.diff(np.r_[0., cumulative])
        lost_intervals = [index for index, (probability, interval) in enumerate(zip(probabilities, intervals, strict=True))
            if probability > 0. and (not math.isfinite(float(interval)) or interval <= 0.)]
        invalid_zero_intervals = [index for index, (probability, interval) in enumerate(zip(probabilities, intervals, strict=True))
            if probability == 0. and interval != 0.]
        result['normalization'].update(cdf_endpoint_one_index=last_positive,
            positive_cdf_interval_loss_indices=lost_intervals, invalid_zero_cdf_interval_indices=invalid_zero_intervals,
            cdf_rule='Full normalized q in unchanged original order; final endpoint one at the last positive atom, with trailing zero plateaus.')
        _need(not lost_intervals and not invalid_zero_intervals,
            'Float64 CDF lost a positive interval or assigned one to a zero mass; the complete conditional draw is unknown')
        selected = int(np.searchsorted(cumulative, uniform, side='right'))
        _need(selected < len(probabilities) and probabilities[selected] > 0.,
            'The original uniform has no selectable positive interval; retain it without redraw or nearest-atom substitution')
        row = result['full_roster'][selected]
        result.update(status=SAMPLED, selected_identity=deepcopy(row['identity']), selected_atom_index=selected,
            selected_physical_mass=row['conditional_atom_mass'], selected_q_atom_mass=row['q_atom_mass'],
            q_atom=row['q_atom_mass'], logq_atom=row['logq_atom'],
            selected_cdf_interval=[0. if selected == 0 else float(cumulative[selected-1]), float(cumulative[selected])],
            target_support_status='not_evaluated; use unchanged target.evaluate at the selected original identity', reason=None)
    except (_Unavailable, KeyError, IndexError, TypeError, ValueError, OverflowError, FloatingPointError) as error:
        result.update(status=UNKNOWN, reason=str(error), selected_identity=None, selected_atom_index=None,
            selected_physical_mass=None, selected_q_atom_mass=None, q_atom=None, logq_atom=None,
            q_atom_is_negative_infinity=False, target_support_status='unknown_conditional_atom_support')
    return result


def select_saved_roster(saved_roster, uniform, *, guidance_distribution=None):
    """Select from authenticated complete physical evidence without anchors/RNG.

    An old selected identity/q/CDF is never reused as the new choice. Original p
    and all zero identities remain. Optional guidance supplies the new COMPLETE
    categorical q only; no energy score or S factor is applied to physical rho.
    """
    result = _base(uniform)
    if guidance_distribution is not None:result['kind'] = GUIDED_KIND
    for key in ('incident_keV', 'source_mm', 'vertices_mm', 'vertex_count', 'roster_vertex_indices', 'support_evidence'):
        if key in saved_roster:result[key] = deepcopy(saved_roster[key])
    if saved_roster.get('status')==CEMETERY:
        if (saved_roster.get('known_zero_support') is True and saved_roster.get('zero_target_cemetery') is True and
            saved_roster.get('selected_identity') is None and saved_roster.get('support_evidence')):
            zero = known_zero_cemetery(uniform, reason=saved_roster['reason'], evidence=saved_roster['support_evidence'])
            zero['saved_all_atom_zero_evidence_reused'] = True
            return zero
        result['reason'] = 'The saved cemetery lacks its explicit all-atom zero proof; no unknown is converted to zero.'
        return result
    try:
        rows = saved_roster.get('full_roster')
        _need(saved_roster.get('roster_complete') is True and type(rows) is list and rows,
              'A complete saved original physical roster is required; no anchor regeneration or selected-subset fallback')
        identities = set(); masses = []
        for index, row in enumerate(rows):
            identity = row['identity']; mass = row['conditional_atom_mass']
            key = tuple(identity[field] for field in IDENTITY_FIELDS)
            _need(row['atom_index']==index and key not in identities and
                  type(mass) in (int,float) and math.isfinite(mass) and mass>=0. and
                  all(type(row[field]) in (int,float) and math.isfinite(row[field]) for field in
                      ('first_deposit_keV', 'intermediate_keV')),
                  'Retain every original counting identity, finite physical mass and saved energy in original order')
            identities.add(key); masses.append(mass)
            original = {field:deepcopy(row[field]) for field in
                        ('atom_index', 'identity', 'conditional_atom_mass', 'first_deposit_keV', 'intermediate_keV')}
            if 'energy_rule' in row:original['energy_rule'] = deepcopy(row['energy_rule'])
            result['full_roster'].append({**original, 'q_atom_mass':None, 'logq_atom':None,
                                           'q_atom_is_negative_infinity':False})
        total = math.fsum(masses)
        _need(math.isfinite(total) and total>0., 'The full saved physical mass sum is unavailable, not a zero-support proof')
        result['roster_complete'] = True
        result['normalization'] = {'physical_mass_sum':total, 'physical_unit_mass_residual':total-1.,
            'physical_masses_modified':False, 'subset_or_truncation_normalization':False,
            'original_atom_count':len(rows), 'zero_physical_mass_count':sum(mass==0. for mass in masses),
            'positive_physical_mass_count':sum(mass>0. for mass in masses),
            'rule':'Complete saved roster only. Physical p is unchanged; q is the declared complete numerical categorical law.'}
        probabilities = []
        if guidance_distribution is not None:
            result['guidance_distribution'] = {key:deepcopy(value) for key, value in guidance_distribution.items() if key!='atoms'}
            _need(guidance_distribution['status']=='available_complete_atom_guidance',
                  'Declared full9 energy guidance is unavailable; no pure-physical fallback is substituted')
            guided = guidance_distribution['atoms']
            _need(len(guided)==len(rows), 'The guide must retain the entire original atom counting roster')
        for index, (row, mass) in enumerate(zip(result['full_roster'], masses, strict=True)):
            physical = mass/total; row['physical_normalized_mass'] = physical
            if guidance_distribution is None:
                probability = physical; log_probability = math.log(mass)-math.log(total) if mass>0. else None
            else:
                item = guided[index]
                _need(item['atom_index']==index and item['identity']==row['identity'] and
                      item['conditional_atom_mass']==mass and item['physical_normalized_mass']==physical,
                      'The numerical guide must preserve each original identity/p and its complete p/S basis')
                probability = item['q_atom_mass']; log_probability = item['logq_atom']
                for key in ('informed_atom_mass', 'log_energy_proposal_score'):
                    row[key] = deepcopy(item[key])
                if 'informed_mass_linear_underflow' in item:
                    row['informed_mass_linear_underflow'] = item['informed_mass_linear_underflow']
            _need(type(probability) in (int,float) and math.isfinite(probability) and probability>=0. and
                  (mass==0. and probability==0. and log_probability is None or
                   mass>0. and probability>0. and type(log_probability) in (int,float) and math.isfinite(log_probability)),
                  'Positive physical mass must retain a positive representable full q; zero mass must retain zero q without trimming')
            row.update(q_atom_mass=probability, logq_atom=log_probability, q_atom_is_negative_infinity=probability==0.)
            probabilities.append(probability)
        result['normalization']['proposal_mass_sum'] = math.fsum(probabilities)
        _need(math.isclose(result['normalization']['proposal_mass_sum'], 1., rel_tol=0., abs_tol=1e-12),
              'The complete declared numerical categorical law is not normalized; no selected-subset repair is applied')
        result['roster_sha256'] = _digest(result['full_roster'])
        cumulative = np.cumsum(probabilities); result['cdf_before_endpoint_one'] = cumulative.tolist()
        last = max(index for index, q in enumerate(probabilities) if q>0.); cumulative[last:] = 1.
        result['cdf'] = cumulative.tolist(); intervals = np.diff(np.r_[0., cumulative])
        lost = [index for index, (q, interval) in enumerate(zip(probabilities, intervals, strict=True)) if
                q>0. and (not math.isfinite(float(interval)) or interval<=0.)]
        invalid_zero = [index for index, (q, interval) in enumerate(zip(probabilities, intervals, strict=True)) if q==0. and interval!=0.]
        result['normalization'].update(cdf_endpoint_one_index=last, positive_cdf_interval_loss_indices=lost,
            invalid_zero_cdf_interval_indices=invalid_zero, saved_physical_roster_reused=True)
        _need(not lost and not invalid_zero, 'The complete numerical CDF lost a positive interval or gave a zero atom mass; retain unknown without redrawing')
        index = int(np.searchsorted(cumulative, uniform, side='right'))
        _need(index<len(rows) and probabilities[index]>0., 'The same saved uniform has no valid positive interval; no replacement atom is chosen')
        selected = result['full_roster'][index]
        result.update(status=SAMPLED, selected_identity=deepcopy(selected['identity']), selected_atom_index=index,
            selected_physical_mass=selected['conditional_atom_mass'], selected_q_atom_mass=selected['q_atom_mass'],
            q_atom=selected['q_atom_mass'], logq_atom=selected['logq_atom'],
            selected_cdf_interval=[0. if index==0 else float(cumulative[index-1]), float(cumulative[index])],
            old_selected_identity_reused=False, target_support_status='not_evaluated; evaluate the newly selected original identity once', reason=None)
    except (_Unavailable, KeyError, IndexError, TypeError, ValueError, OverflowError, FloatingPointError) as error:
        result.update(status=UNKNOWN, reason=str(error), selected_identity=None, selected_atom_index=None,
            selected_physical_mass=None, selected_q_atom_mass=None, q_atom=None, logq_atom=None,
            q_atom_is_negative_infinity=False, target_support_status='unknown_conditional_atom_support')
    return result
