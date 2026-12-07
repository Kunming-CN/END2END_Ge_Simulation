"""Measured-strip starts for an explicitly declared finite interaction count.

Cell multisets cover every measured strip, including repeated cells.  Their
canonical slot order is only an enumeration convention, not photon chronology.
No N, source, physical order or prior is inferred.  Positive edge energies are
initial guidance: half the sum of each endpoint's charge divided by its degree.
They preserve the face-average total algebraically, but need not preserve each
individual strip charge.  The saved marginal discrepancies are not topology
rejection criteria.

One hypothesis at a time delegates to the existing center-template Z/E/common-
onset engine, preserving its distinct basins and every start outcome.  This
uses its original all34/29-sample ADC window, not a fabricated full-window
template.  It is not a source-constrained chain fit, native qualification,
interaction-count decision, or calibrated uncertainty.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from itertools import combinations_with_replacement, product
import math

KIND = 'gegi_measured_finite_chain_initialization_v1'
ENERGY_RULE = 'E_slot=(E_x/degree_x+E_y/degree_y)/2; degrees count repeated cell slots.'
SLOT_RULE = 'Lexicographically nondecreasing measured contact-pair multiset; slots are not physical photon order and carry no permutation prior.'
SCOPE = ('Declared finite site-count initialization from original measured collector energies '
    'and all34 ADC center-template residuals. Every covering cell multiset and distinct '
    'center basin remains, including repeated cells and unknown/missing-template outcomes. '
    'Center XY, free Z/E/common onset and charge-allocation seeds are numerical guidance only. '
    'No truth/source selection, N/order/atom prior, physical chain constraint, native query, '
    'source inference, covariance or scientific compatibility claim is supplied.')


def _collector_values(collectors):
    values = {}
    for row in collectors:
        contact = row['contact_id']; energy = row['slow_energy_keV']
        if (type(contact) is not int or contact not in (*range(1, 17), *range(18, 34)) or contact in values or
            type(energy) not in (int, float) or not math.isfinite(energy) or energy < 5.):
            raise ValueError('Use distinct original nonguard measured strips with finite slow energy at least 5 keV')
        values[contact] = energy
    return values


def _hypothesis(cells, values, index):
    degree = Counter(contact for cell in cells for contact in cell)
    energies = [(values[x]/degree[x]+values[y]/degree[y])/2. for x, y in cells]
    if any(not math.isfinite(energy) or energy <= 0. for energy in energies):
        raise ValueError('The declared cell multiset has no representable positive charge-allocation seed')
    predicted = {contact: math.fsum(energy for cell, energy in zip(cells, energies, strict=True)
        if contact in cell) for contact in sorted(values)}
    total = math.fsum(energies); target_total = math.fsum(values.values())/2.
    return {'hypothesis_index': index, 'site_count': len(cells), 'cells': [list(cell) for cell in cells],
        'energies_keV': energies, 'strip_diagnostics': [
            {'contact_id': contact, 'measured_slow_energy_keV': values[contact], 'degree': degree[contact],
                'initial_slot_sum_keV': predicted[contact], 'residual_keV': predicted[contact]-values[contact]}
            for contact in sorted(values)],
        'total_measured_face_average_keV': target_total, 'total_initial_energy_keV': total,
        'floating_total_residual_keV': total-target_total,
        'energy_initialization_rule': ENERGY_RULE, 'slot_order_rule': SLOT_RULE,
        'strip_residuals_used_to_filter': False, 'physical_strip_conservation_claimed': False}


def measured_chain_hypotheses(collectors, site_count):
    """Yield ALL covering cell multisets for one explicit integer N>=2.

    Enumeration is deterministic: sorted X/Y contacts, lexicographic cells and
    combinations_with_replacement, with contiguous retained hypothesis indices.
    Only exact strip coverage defines this topology catalog.  There is no LS
    sign filter, energy-residual cutoff, truth input, source, count ceiling or
    physical-order weighting.  An impossible coverage has no hypotheses; the
    caller retains that original ID and requested N as unavailable.
    """
    if type(site_count) is not int or site_count < 2:
        raise ValueError('Explicitly declare an integer site_count >=2; no interaction count is selected automatically')
    values = _collector_values(collectors)
    xs = sorted(contact for contact in values if contact <= 16)
    ys = sorted(contact for contact in values if contact >= 18)
    if not xs or not ys or site_count < max(len(xs), len(ys)):
        return
    required = set(values); index = 0
    for cells in combinations_with_replacement(tuple(product(xs, ys)), site_count):
        if {contact for cell in cells for contact in cell} != required:
            continue
        yield _hypothesis(cells, values, index)
        index += 1


def checked_config(config=None):
    """Reuse, without copying, the existing center engine's seven settings."""
    import gegi_center_native_seed as center
    return center.checked_config(config)


def chain_start(alternative, interaction_order, branch):
    """Copy one center alternative into explicitly ordered chain free coordinates.

    This is only a numerical start.  The unchanged common onset is an initial
    guess for first-interaction onset; no flight or source-to-first time is
    added here.  The later fixed-source/atom embedding recomputes physical
    energies and internal flight, and may reject this unsupported initial point.
    No source, line, atom, N, branch or physical order is selected by this map.
    """
    positions = alternative['positions_mm']; energies = alternative['energies_keV']
    cells = alternative['cells']; onset = alternative['onset_relative_to_trigger_ns']
    n = len(positions); order = list(interaction_order)
    finite = lambda value: type(value) in (int, float) and math.isfinite(value)
    if (n < 2 or len(energies) != n or len(cells) != n or
        any(len(xyz) != 3 or not all(finite(value) for value in xyz) for xyz in positions) or
        any(not finite(value) or value <= 0. for value in energies) or not finite(onset) or
        len(order) != n or any(type(index) is not int for index in order) or sorted(order) != list(range(n)) or
        branch not in ('absorption', 'escape')):
        raise ValueError('Use finite measured positions/positive energies/common onset and an explicit full physical order/branch')
    free = [value for index in order for value in positions[index]]
    if branch == 'escape':
        free.append(energies[order[-1]])
    free.append(onset)
    return {'kind': KIND+'_chain_start', 'status': 'numerical_initialization_only',
        'vertex_count': n, 'branch': branch, 'interaction_order': order,
        'cells': deepcopy(cells), 'start_free_vector': free,
        'common_onset_initial_value_ns': onset,
        'mapping_rule': 'Positions follow the explicit physical order; cells remain in original initializer slot order. Escape alone copies the last ordered measured energy. The unchanged common onset is the last free coordinate.',
        'energy_clock_support_status': 'not_evaluated; downstream fixed-source/atom embedding must retain unsupported-start failures',
        'new_energy_or_flight_evaluation': False, 'scope': SCOPE}


def fit_one_hypothesis(volts, collectors, templates, hypothesis, *, config):
    """Return JSON-only center guidance for one immutable measured hypothesis.

    The caller owns exact acquisition/ADC/calibration identities and per-
    hypothesis persistence.  ``templates`` comes from
    gegi_joint_calibration.load(center_calibration), without a direct grid.
    Genuine fitting exceptions propagate so the caller can retain their failure;
    failed optimizer outcomes and missing templates stay explicit in the result.
    No native, physical density, exact-bin ADC likelihood, selector/noise draw
    or random draw is performed here; the old Gaussian center residual is fit.
    """
    import gegi_center_native_seed as center

    index = hypothesis['hypothesis_index']; count = hypothesis['site_count']
    cells = tuple(tuple(cell) for cell in hypothesis['cells']); values = _collector_values(collectors)
    if (type(index) is not int or index < 0 or type(count) is not int or count < 2 or count != len(cells) or
        cells != tuple(sorted(cells)) or any(len(cell) != 2 or cell[0] not in values or cell[1] not in values or
            not 1 <= cell[0] <= 16 or not 18 <= cell[1] <= 33 for cell in cells) or
        {contact for cell in cells for contact in cell} != set(values) or
        hypothesis != _hypothesis(cells, values, index)):
        raise ValueError('Keep the exact declared covering multiset and its original measured energy seeds')
    fit = center.fit_observation(volts, collectors, templates,
        hypotheses=[(cells, hypothesis['energies_keV'])], config=checked_config(config))
    result = deepcopy(fit)
    result['delegated_center_kind'] = result['kind']; result['center_engine_status'] = result['status']
    result['kind'] = KIND+'_hypothesis'; result['hypothesis'] = deepcopy(hypothesis); result['site_count'] = count
    for row in result['alternatives']+result['center_start_outcomes']:
        row['hypothesis_index'] = index
    result['unseeded_hypothesis_indices'] = [index] if result['unseeded_hypothesis_indices'] else []
    unknown = []
    if result['missing_hypotheses']:
        unknown.append('missing_center_templates_or_no_usable_start_for_this_original_topology')
    if any(row.get('optimizer_success') is False for row in result['center_start_outcomes']):
        unknown.append('one_or_more_center_optimizer_starts_unsuccessful_retained')
    if not result['alternatives'] and not unknown:
        unknown.append('no_center_initialization_for_this_original_topology')
    result['status'] = ('initialization_retained_with_unknown' if unknown else 'center_initialization_retained')
    result['unknown_reasons'] = unknown
    result['fit_window_times_ns'] = center.candidate.joint.SAMPLE_NS.tolist()
    result['fit_window_scope'] = 'Original all34/29-sample center-template window. Full retained ADC/context remains a separate binding for later native fitting; no template padding or extrapolation is supplied.'
    result['scope'] = SCOPE
    return result
