"""Reuse only sealed exact-mean conditional ADC responses, never history weights.

An original full-context score binds its own prepared document and arrays. Its
wrapper may have changed since completion; only the five likelihood/analog
producers below must match the current target. Old files are only read. A saved
unknown quadrature response remains unknown when its exact target/mean matches.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import numpy as np

import gegi_event_store as storage
import scenario_workflow as W

KIND = 'gegi_saved_conditional_response_reuse_v1'
FULL_KIND = 'gegi_full_context_latent_integral_v1'
MEASUREMENT_KIND = 'gegi_all_pre_codes_conditional_adc_target_v1'
RESPONSE_KIND = 'gegi_conditional_two_pole_adc_context_v1'
PRODUCERS = ('tools/gegi_conditional_adc_context.py', 'tools/gegi_candidate_adc_window.py',
             'tools/gegi_adc_measurement_kernel.py', 'tools/gegi_digital_readout.py',
             'tools/gegi_pulse_stream.py')
SCOPE = ('Reuse an original conditional ADC response only for the same original observation, '
         'measurement target, response producers and byte-identical full signal mean. '
         'New rows retain their current history weights, allocations and denominators. '
         'Saved unknown responses remain unknown; old terms and summaries are never reused.')


def _binding(path):
    path = Path(path).resolve()
    W.require(path.is_relative_to(W.ROOT), 'Keep saved conditional-response inputs inside this project.')
    return {'ref': path.relative_to(W.ROOT).as_posix(), 'sha256': W.sha(path)}


def _bound(binding):
    path = W.safe_path(W.ROOT, binding['ref'])
    W.require(W.sha(path) == binding['sha256'], 'Saved conditional-response input changed: '+binding['ref'])
    return path


def _bytes(value):
    array = np.asarray(value)
    return array.dtype.str, array.shape, array.tobytes(order='C')


def _load(score_path):
    """Validate old file bindings without calling today's full-context wrapper."""
    score_binding = _binding(score_path); score_path = _bound(score_binding)
    score = W.read(score_path); prepared_path = score_path.parent/'prepared.json'
    W.require(score.get('kind') == FULL_KIND and
              score.get('bindings', {}).get('measurement_kind') == MEASUREMENT_KIND,
              'Declare a completed original all-pre-code full-context score.')
    prepared_binding = {'ref': prepared_path.relative_to(W.ROOT).as_posix(),
                        'sha256': score['bindings']['prepared_sha256']}
    prepared = W.read(_bound(prepared_binding))
    W.require(prepared.get('kind') == FULL_KIND and
              prepared['measurement_contract']['kind'] == MEASUREMENT_KIND and
              score['measurement_contract'] == prepared['measurement_contract'] and
              score['bindings']['source_sha256'] == prepared['source_sha256'],
              'The saved score and its original prepared target differ.')
    bindings = {'score': score_binding, 'prepared': prepared_binding}
    for role, name in (('observed', 'observed-context.npz'), ('means', 'signal-means.npz')):
        bindings[role] = {'ref': (score_path.parent/name).relative_to(W.ROOT).as_posix(),
                          'sha256': prepared['artifacts'][name]}
        _bound(bindings[role])
    W.require(len(score['rows']) == len(prepared['rows']) and all(
        row['ordinal'] == ordinal == original['ordinal'] and row['history_id'] == original['history_id']
        for ordinal, (row, original) in enumerate(zip(score['rows'], prepared['rows'], strict=True))),
        'Use a complete original score retaining every prepared history identity.')
    return bindings, score, prepared


def _reasons(prepared, observed, target):
    reasons = []
    if prepared['original_trigger_id'] != target['original_trigger_id']:
        reasons.append('different_original_trigger_id')
    if target['archive'] not in prepared['input_bindings']:
        reasons.append('different_original_archive_binding')
    for name in ('onset_support_ns', 'measurement_contract', 'native_response_identity'):
        if prepared[name] != target[name]:
            reasons.append('different_'+name)
    if any(prepared['source_sha256'].get(ref) != target['source_sha256'].get(ref) or
           target['source_sha256'].get(ref) is None for ref in PRODUCERS):
        reasons.append('different_conditional_response_producers')
    for key in ('codes', 'times_ns'):
        if _bytes(observed[key]) != _bytes(target[key]):
            reasons.append('different_observed_'+key+'_bytes')
    return reasons


def declare(score_paths, target):
    """Bind explicit old completed scores and retain target mismatches as misses."""
    sources = []
    for path in score_paths or ():
        bindings, _, prepared = _load(path)
        with np.load(_bound(bindings['observed']), allow_pickle=False) as observed:
            reasons = _reasons(prepared, observed, target)
        sources.append({**bindings, 'compatible_target': not reasons, 'incompatibility_reasons': reasons})
    return {'kind': KIND, 'sources': sources, 'scope': SCOPE}


class SavedConditionalResponses:
    """Expose log_likelihood while preserving source response/ordinal receipts."""

    def __init__(self, window, declaration, target):
        self.window = window; self.catalog = {}; self.last_reuse = None
        self.sources = declaration.get('sources', [])
        W.require(declaration.get('kind') == KIND, 'Use the declared saved conditional-response inputs.')
        for source in self.sources:
            # The declaration binds the old files; never validate their wrapper
            # against the current wrapper or reconstruct an old score/summary.
            for role in ('score', 'prepared', 'observed', 'means'):
                _bound(source[role])
            bindings, score, prepared = _load(_bound(source['score']))
            W.require(all(bindings[role] == source[role] for role in bindings),
                      'A saved response declaration changed its original file bindings.')
            with np.load(_bound(source['observed']), allow_pickle=False) as observed:
                reasons = _reasons(prepared, observed, target)
            W.require((not reasons) is source['compatible_target'] and
                      reasons == source['incompatibility_reasons'],
                      'Saved response target compatibility changed after preparation.')
            if reasons:
                continue
            with np.load(_bound(source['means']), allow_pickle=False) as means:
                expected = {str(i) for i, row in enumerate(prepared['rows']) if row['native_qualified']}
                W.require(set(means.files) == expected, 'Keep the original qualified full signal-mean census.')
                for ordinal, row in enumerate(score['rows']):
                    response = row['response']
                    if response is None:
                        continue  # Not evaluated is not a saved unknown likelihood.
                    W.require(response.get('kind') == RESPONSE_KIND and str(ordinal) in expected,
                              'A saved conditional response lacks its qualified original signal mean.')
                    signal = means[str(ordinal)]
                    digest = storage.sha(np.asarray(signal, dtype='<f8', order='C'))
                    W.require(digest == prepared['rows'][ordinal]['full_mean_sha256'],
                              'Saved full signal-mean identity changed.')
                    if response.get('conditioning') != window.contract:
                        continue
                    key = _bytes(signal)
                    self.catalog.setdefault(key, {'response': response, 'receipt': {
                        'source_score': source['score'], 'source_ordinal': ordinal,
                        'signal_mean_sha256': digest, 'response_status': response['status']}})

    def begin_row(self):
        self.last_reuse = None

    def log_likelihood(self, signal_mean):
        saved = self.catalog.get(_bytes(signal_mean))
        if saved is None:
            return self.window.log_likelihood(signal_mean)
        self.last_reuse = deepcopy(saved['receipt'])
        return deepcopy(saved['response'])

    __call__ = log_likelihood

    def receipt(self, rows):
        matched = [{'ordinal': row['ordinal'], **row['conditional_response_reuse']}
                   for row in rows if row.get('conditional_response_reuse') is not None]
        return {'kind': KIND, 'sources': self.sources, 'matched_count': len(matched),
            'matched_unknown_response_count': sum(row['response_status'] != 'completed' for row in matched),
            'new_response_count': sum(row['response'] is not None and row.get('conditional_response_reuse') is None for row in rows),
            'unevaluated_count': sum(row['response'] is None for row in rows),
            'matched_rows': matched, 'scope': SCOPE}
