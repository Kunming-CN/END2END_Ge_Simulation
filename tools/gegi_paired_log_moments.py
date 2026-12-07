"""Stable first-order empirical paired moments without subtracting huge log means.

Let X_i=exp(logx_i-max(logx)), Y_i=exp(logy_i-max(logy)), Sx=sum X,
Sy=sum Y. Normalized influences are d_i=n*(X_i*Sy-Y_i*Sx)/(Sx*Sy).
Each cross pair X_i*Y_j-Y_i*X_j is evaluated once in signed-log arithmetic
and supplied with opposite signs to i and j. This preserves proportional-row
invariance and tiny nonzero influences even when linear tails underflow.
Since each lane is normalized, sum d_i=0; empirical variance of the first-order
log-ratio estimate is sum d_i^2/[n*(n-1)], not a subtraction of covariance terms.
These finite empirical moments do not calibrate source precision or convergence.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path

import gegi_population_selection_refinement as refinement

W = refinement.W
KIND = 'gegi_saved_paired_log_moments_v1'
DECLARATION_KIND = KIND+'_declaration'
SOURCE_KIND = 'gegi_saved_population_projected_noise_v1'


def _logadd(a, b):
    if a is None:
        return b
    if b is None:
        return a
    high, low = max(a, b), min(a, b)
    return high+math.log1p(math.exp(low-high))


def _difference(a, b):
    """(sign, ln|exp(a)-exp(b)|), with None denoting an exact zero term."""
    if a == b:
        return 0, None
    if a is None:
        return -1, b
    if b is None:
        return 1, a
    if a > b:
        return 1, a+math.log(-math.expm1(b-a))
    return -1, b+math.log(-math.expm1(a-b))


def _signed_sum(terms):
    # Cancel identical opposite terms before adding; a small term must not
    # disappear behind a large pair that subsequently cancels exactly.
    counts = {}
    for sign, value in terms:
        if sign:
            counts[value] = counts.get(value, 0)+sign
    remaining = [(1 if count > 0 else -1, value+math.log(abs(count)))
        for value, count in counts.items() if count]
    sign, value = 0, None
    for next_sign, next_value in sorted(remaining, key=lambda item: item[1], reverse=True):
        if not sign:
            sign, value = next_sign, next_value
        elif sign == next_sign:
            value = _logadd(value, next_value)
        else:
            change, value = _difference(value, next_value)
            sign = sign*change
    return sign, value


def _normalize(logrows, count):
    high = max(value for value in logrows if value is not None)
    relative = [None if value is None else value-high for value in logrows]
    W.require(all(value is None or math.isfinite(value) for value in relative),
        'The relative log-row range must be representable; do not silently drop finite input rows.')
    total = math.fsum(math.exp(value) for value in relative if value is not None)
    ln_total = math.log(total)
    linear = [0. if value is None else count*math.exp(value)/total for value in relative]
    logs = [None if value is None else math.log(count)+value-ln_total for value in relative]
    return relative, ln_total, linear, logs, {'max_log_row': high,
        'relative_log_rows': relative, 'relative_sum': total, 'ln_relative_sum': ln_total,
        'rule': 'n*exp(logrow-max_logrow)/sum(exp(logrow-max_logrow)); no logrow-logmean subtraction.'}


def paired_log_moments(numerator_logrows, denominator_logrows, *, count, unknown_population_ids=()):
    """One original independent population per slot; None is a zero known term.

    Unknown completion IDs remain separate. A None known contribution never
    asserts physical probability zero. The original count cannot shrink.
    """
    xlogs, ylogs = list(numerator_logrows), list(denominator_logrows)
    W.require(type(count) is int and count > 0 and len(xlogs) == len(ylogs) == count and
        all(value is None or type(value) in (int, float) and math.isfinite(value) for value in xlogs+ylogs),
        'Supply all original population slots with finite log contributions or explicit None known zeros.')
    unknown = list(unknown_population_ids)
    base = {'kind': KIND+'_moment', 'status': 'unavailable', 'population_count': count,
        'unknown_population_ids': unknown, 'first_order_log_ratio_mcse': None,
        'empirical_first_order_log_ratio_mcse': None,
        'ln_empirical_first_order_log_ratio_mcse': None,
        'ln_empirical_log_ratio_variance': None, 'log_ratio_delta_method_variance': None,
        'empirical_variance_is_zero': None, 'linear_mcse_underflow': False,
        'linear_variance_underflow': False, 'normalised_paired_sample_covariance': None,
        'normalised_mean_covariance': None,
        'scope': 'First-order empirical paired-population log-ratio moments only, with original n. Unknown completion remains unavailable for the full target. Zero empirical variance, small MCSE or a positive log-domain moment does not establish calibrated source precision, sufficient tails, convergence or coverage.'}
    if count < 2 or not any(value is not None for value in xlogs) or not any(value is not None for value in ylogs):
        return {**base, 'reason': 'At least two original populations and a positive known contribution in both lanes are required.'}
    rx, lnx, x, normalized_x, normalization_x = _normalize(xlogs, count)
    ry, lny, y, normalized_y, normalization_y = _normalize(ylogs, count)
    terms = [[] for _ in range(count)]
    for i in range(count):
        for j in range(i+1, count):
            a = None if rx[i] is None or ry[j] is None else rx[i]+ry[j]
            b = None if ry[i] is None or rx[j] is None else ry[i]+rx[j]
            W.require(all(value is None or math.isfinite(value) for value in (a, b)),
                'The signed cross-log range is not representable; do not replace it by zero.')
            sign, value = _difference(a, b)
            if sign:
                terms[i].append((sign, value)); terms[j].append((-sign, value))
    influences = []
    ln_square_sum = None
    for i, row_terms in enumerate(terms):
        sign, value = _signed_sum(row_terms)
        if sign:
            value += math.log(count)-lnx-lny
            ln_square_sum = _logadd(ln_square_sum, 2.*value)
        influences.append({'row_ordinal': i, 'normalized_numerator': x[i], 'normalized_denominator': y[i],
            'ln_normalized_numerator': normalized_x[i], 'ln_normalized_denominator': normalized_y[i],
            'influence_sign': sign, 'ln_absolute_influence': value,
            'linear_absolute_influence': 0. if value is None else math.exp(value),
            'linear_influence_underflow': value is not None and math.exp(value) == 0.})
    mx, my = math.fsum(x)/count, math.fsum(y)/count
    xx = math.fsum((value-mx)**2 for value in x)/(count-1)
    yy = math.fsum((value-my)**2 for value in y)/(count-1)
    xy = math.fsum((a-mx)*(b-my) for a, b in zip(x, y))/(count-1)
    zero = ln_square_sum is None
    ln_variance = None if zero else ln_square_sum-math.log(count)-math.log(count-1)
    ln_mcse = None if zero else .5*ln_variance
    variance = 0. if zero else math.exp(ln_variance)
    mcse = 0. if zero else math.exp(ln_mcse)
    variance_underflow = not zero and variance == 0.
    mcse_underflow = not zero and mcse == 0.
    result = {**base, 'normalization': {'numerator': normalization_x, 'denominator': normalization_y},
        'rows': influences, 'empirical_variance_is_zero': zero,
        'empirical_first_order_log_ratio_mcse': None if mcse_underflow else mcse,
        'ln_empirical_first_order_log_ratio_mcse': ln_mcse,
        'ln_empirical_log_ratio_variance': ln_variance,
        'log_ratio_delta_method_variance': None if variance_underflow else variance,
        'linear_mcse_underflow': mcse_underflow,
        'linear_variance_underflow': variance_underflow,
        'normalised_paired_sample_covariance': [[xx, xy], [xy, yy]],
        'normalised_mean_covariance': [[xx/count, xy/count], [xy/count, yy/count]],
        'influence_method': 'Signed-log cross pairs n*(X_i*Y_j-Y_i*X_j)/(Sx*Sy), with opposite shared terms for i/j; sum_i d_i=0 by normalized-lane identity.',
        'variance_method': 'sum_i d_i^2/[n*(n-1)] in the log domain; never covariance subtraction or an ESS/epsilon clamp.'}
    if unknown:
        result.update(status='unavailable_full_target_unknown_contributions',
            reason='Known-part empirical moments are retained, but full-target unknown contributions remain.')
    elif zero:
        result.update(status='unavailable_zero_empirical_variance',
            reason='All represented signed-log influences cancel exactly. Zero empirical variance does not establish exact precision.')
    else:
        result.update(status='available_first_order_empirical_log_moment',
            first_order_log_ratio_mcse=None if mcse_underflow else mcse,
            reason='A nonzero empirical log-domain moment is retained. Unrepresentable linear fields are None with underflow=true; log-domain availability does not establish calibrated precision.')
    return result


def summarize(root, declaration):
    """One new paired-moment calculation from a bound projected-noise result."""
    root = Path(root).resolve(); read, _, bindings = refinement._reader(root)
    W.require(declaration.get('kind') == DECLARATION_KIND, 'Declare the exact saved projected-noise result.')
    original = read(declaration['source_result'])
    W.require(original['kind'] == SOURCE_KIND and original['status'] == 'numerically_unresolved_projected_noise_selection' and
        original['population_count'] == len(original['rows']), 'Use the complete sealed projected-noise result and original row denominator.')
    unknown = list(dict.fromkeys(original['numerator']['unknown_population_ids']+original['selection']['unknown_population_ids']))
    stable = paired_log_moments([row['log_weighted_numerator'] for row in original['rows']],
        [row['log_weighted_selection'] for row in original['rows']], count=original['population_count'], unknown_population_ids=unknown)
    result = deepcopy(original)
    original_counts = {key: deepcopy(value) for key, value in original.items() if key.startswith('new_')}
    for key in original_counts:
        result[key] = 0
    result.update(kind=KIND, status='numerically_unresolved_stable_paired_log_moments',
        source_result=deepcopy(declaration['source_result']), numerical_error=stable,
        original_numerical_error=deepcopy(original['numerical_error']),
        original_computation_counts=original_counts, original_sums_rows_point_unchanged=True,
        original_error_preserved_verbatim=True,
        numerical_error_provenance='numerical_error is the stable max-shift/signed-log empirical correction; original_numerical_error retains the complete sealed error object without modification.',
        derivation_source_sha256={'tools/'+Path(__file__).name: W.sha(__file__)},
        input_bindings=list({item['ref']: item for item in [*original['input_bindings'], *bindings.values()]}.values()),
        new_saved_paired_moment_calculations=1, old_normalizations_recomputed=False,
        scope=original['scope']+' Stable max-shift/signed-log empirical paired moments replace the derived default error only. Original sums, rows, point and concentration are unchanged; the original error remains verbatim in original_numerical_error and the sealed source. Source inference remains numerically unresolved.')
    return result


def write_result(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
        'Keep the explicit declaration and independent paired-moment correction in this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The paired-moment declaration changed during calculation.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
        'original_sums_rows_point_unchanged': True, 'original_error_preserved_verbatim': True,
        'new_saved_paired_moment_calculations': 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('refine',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_result(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
