"""Seed exact saved native groups before the existing latent collect stage.

The complete canonical injection_group, including event/history identity and all
metadata, must match byte for byte. Old plans, completed stores and failures are
read-only. This copies native event/signals only; no history weight, ADC score,
noise, normalization, worker or field calculation is run.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import sqlite3

import gegi_candidate_latent_integral as integral

bridge = integral.bridge
W = integral.W
KIND = 'gegi_exact_saved_native_seed_v1'


def _binding(path):
    return bridge.binding(Path(path).resolve())


def _bound(item):
    return bridge.selection._bound(item)


def _readonly_store(path):
    store = object.__new__(bridge.storage.Store)
    store.path = path.resolve()
    store.db = sqlite3.connect(store.path.as_uri() + '?mode=ro', uri=True)
    return store


def _request(output, plan):
    path = output / 'native-request.json'
    if not path.exists():
        bridge.native.mixed.native_request(output, max(1, len(plan['histories'])),
            response_mode='native_signals_only_v1',
            event_id_policy=bridge.native.mixed.STREAMING_EVENT_ID_POLICY,
            drift_cap_ns=1000., corrected_native=True)
    request = W.read(path)
    W.require(request['selection']['threads'] == 1 and request['response_mode'] == 'native_signals_only_v1' and
        request['numerics']['field_policy'] == 'reuse-only' and request['numerics']['drift_cap_ns'] == 1000. and
        request['numerics']['analytic_semiconductor_boundary'] is True and
        request['numerics']['cached_drift_precision_bits'] == 64,
        'Keep the existing corrected single-worker cached-field request.')
    return path, request


def _source(seal_binding, target_output, target_plan, target_request, stack):
    seal_path = _bound(seal_binding)
    W.require(seal_path.name == 'native-complete.json' and seal_path.parent != target_output,
              'Bind a distinct completed latent native prefix by native-complete.json.')
    prefix = seal_path.parent
    complete = W.read(seal_path)
    plan_binding = {'ref': (prefix / 'plan.json').relative_to(W.ROOT).as_posix(),
                    'sha256': complete['plan_sha256']}
    plan = W.read(_bound(plan_binding))
    W.require(complete['kind'] == plan['kind'] == integral.KIND and
        complete['new_field_solve'] is False and
        complete['native_response_identity'] == plan['native_response_identity'] == target_plan['native_response_identity'] and
        plan['native_channels'] == target_plan['native_channels'],
        'Saved native prefix has a different model, response, channel or completion identity.')
    integral._records(plan, complete['records'])
    files = {'native-complete.json': seal_binding, 'plan.json': plan_binding}
    for name, digest in complete['artifacts'].items():
        item = {'ref': (prefix / name).relative_to(W.ROOT).as_posix(), 'sha256': digest}
        _bound(item)
        files[name] = item
    W.require({'native-request.json', 'native-ready.json', 'native.sqlite'} <= files.keys(),
              'A saved prefix must bind its original native request, ready state and store.')
    ready = W.read(_bound(files['native-ready.json']))
    request = W.read(_bound(files['native-request.json']))
    actual = bridge.admission.native_response_identity(request, field_precision_bits=ready['fields']['precision_bits'])
    target_identity = bridge.admission.native_response_identity(target_request, field_precision_bits=ready['fields']['precision_bits'])
    W.require(actual == target_identity == target_plan['native_response_identity'] and
        ready['new_field_solve'] is False and ready['channels'] == target_plan['native_channels'] and
        [row['id'] for row in ready['channels']] == list(bridge.digital.CONTACT_IDS) and
        ready['field_cache_sha256'] == request['field_cache']['sha256'] == target_request['field_cache']['sha256'] and
        request['response_mode'] == target_request['response_mode'] == 'native_signals_only_v1',
        'Reuse requires the exact model, field cache, native arithmetic and all34 channel metadata.')
    store = _readonly_store(_bound(files['native.sqlite']))
    stack.callback(store.close)
    identity = store.db.execute('SELECT body FROM identity WHERE singleton=1').fetchone()
    expected_identity = {'kind': bridge.storage.KIND, 'identity': {
        'plan_sha256': plan_binding['sha256'], 'request_sha256': files['native-request.json']['sha256']}}
    W.require(identity is not None and identity[0] == bridge.storage.encoded(expected_identity),
              'The original native store belongs to another plan/request.')
    completion = store.db.execute('SELECT body FROM completion WHERE singleton=1').fetchone()
    W.require(completion is not None, 'Reuse only a sealed original native store.')
    sealed = json.loads(completion[0])
    W.require(sealed['plan_sha256'] == plan_binding['sha256'] and sealed['records'] == complete['records'],
              'Original native completion metadata differs from its sealed store.')
    requested = [(ordinal, 0) for ordinal, history in enumerate(plan['histories']) if history['native_requestable']]
    W.require(list(store.keys()) == requested, 'Keep all original requested native IDs, including failed responses.')
    return {'prefix': prefix, 'files': files, 'plan': plan, 'complete': complete, 'store': store}


def seed(output, old_prefix_binding):
    """Copy exact saved groups; leave the target store unsealed for collect.

    ``old_prefix_binding`` is one binding or a list of bindings to original
    ``native-complete.json`` files. Existing target rows are never overwritten.
    Calling again reuses the sealed seed receipt and verifies its matched rows.
    """
    output, plan = integral.checked(output)
    seals = [old_prefix_binding] if isinstance(old_prefix_binding, dict) else list(old_prefix_binding)
    W.require(seals and len({item['ref'] for item in seals}) == len(seals),
              'Declare distinct completed source-prefix bindings.')
    plan_binding = _binding(output / 'plan.json')
    request_path, request = _request(output, plan)
    request_binding = _binding(request_path)
    identity = {'plan_sha256': plan_binding['sha256'], 'request_sha256': request_binding['sha256']}
    receipt_path = output / 'seed-reuse.json'
    previous = W.read(receipt_path) if receipt_path.exists() else None
    if previous is not None:
        W.require(previous['kind'] == KIND and previous['plan'] == plan_binding and
                  previous['request'] == request_binding and previous['source_prefix_bindings'] == seals,
                  'Preserve a different existing native seed declaration.')
    with ExitStack() as stack:
        sources = [_source(item, output, plan, request, stack) for item in seals]
        index = {}
        for source in sources:
            for ordinal, history in enumerate(source['plan']['histories']):
                if not history['native_requestable']:
                    continue
                group = bridge.injection_group(history, ordinal)
                body = bridge.storage.encoded(group)
                digest = bridge.storage.sha(body)
                record = source['complete']['records'][ordinal]
                W.require(record['input_sha256'] == digest and record['ordinal'] == ordinal and
                    record['history_id'] == history['history_id'], 'Original native input/ordinal/history binding changed.')
                index.setdefault(digest, []).append((source, ordinal, body))
        target = bridge.storage.Store(output / 'native.sqlite', identity, create=not (output / 'native.sqlite').exists())
        stack.callback(target.close)
        requested = {(ordinal, 0) for ordinal, history in enumerate(plan['histories']) if history['native_requestable']}
        W.require(set(target.keys()) <= requested, 'Target store contains an undeclared native identity.')
        records, counts, branch_counts = [], Counter(), Counter()
        for ordinal, history in enumerate(plan['histories']):
            row = {'ordinal': ordinal, 'history_id': history['history_id'], 'branch': history['branch'],
                   'native_requestable': history['native_requestable']}
            if not history['native_requestable']:
                row['status'] = 'not_native_requestable'
                records.append(row)
                counts['not_native_requestable'] += 1
                continue
            counts['requested_groups'] += 1
            group = bridge.injection_group(history, ordinal)
            body = bridge.storage.encoded(group)
            digest = bridge.storage.sha(body)
            row['input_sha256'] = digest
            existing = target.has(ordinal, 0, digest)  # A conflicting input raises; it is never overwritten.
            matches = index.get(digest, [])
            if not matches:
                row['status'] = 'no_exact_source_match'
                row['already_present_exact_target'] = existing
                counts['missing_groups'] += 1
                if not existing:
                    counts['remaining_native_groups'] += 1
                records.append(row)
                continue
            source, source_ordinal, source_body = matches[0]
            W.require(body == source_body, 'Complete native injection bytes differ despite their digest.')
            W.require(source_ordinal == ordinal, 'Exact injection reuse cannot relabel original event IDs.')
            event, signals = source['store'].read(source_ordinal, 0, with_signals=True)
            W.require(source['store'].has(source_ordinal, 0, digest) and event['event_id'] == ordinal and
                event['input_event_sha256'] == digest and bridge.storage.encoded(event['input_group']) == body and
                event.get('response_mode') == 'native_signals_only_v1',
                'Saved event must preserve the full native injection and original identity.')
            if not existing:
                W.require(previous is None, 'A previously sealed seed receipt lost a required native row.')
                target.append(ordinal, 0, event, signals, digest)
                counts['newly_seeded_groups'] += 1
            else:
                counts['already_present_exact_groups'] += 1
            retained, retained_signals = target.read(ordinal, 0, with_signals=True)
            W.require(retained['input_event_sha256'] == digest and bridge.storage.encoded(retained['input_group']) == body and
                      retained.get('response_mode') == 'native_signals_only_v1', 'Target exact native row changed.')
            qualified = bridge.digital.terminal_contacts_complete(retained) and retained_signals is not None
            counts['seeded_groups'] += 1
            counts['native_qualified_seeded' if qualified else 'unknown_seeded'] += 1
            branch_counts[history['branch']] += 1
            row.update(status='already_present_exact' if existing else 'copied_saved_native',
                source_native_complete=source['files']['native-complete.json'], source_ordinal=source_ordinal,
                source_history_id=source['plan']['histories'][source_ordinal]['history_id'],
                source_event_metadata_sha256=bridge.storage.sha(bridge.storage.encoded(event)),
                retained_event_metadata_sha256=bridge.storage.sha(bridge.storage.encoded(retained)),
                native_status=retained['status'], native_qualified=qualified,
                source_native_status=event['status'], source_signals_present=signals is not None)
            records.append(row)
        if previous is not None:
            W.require(previous['seeded_groups'] == counts['seeded_groups'] and
                previous['missing_groups'] == counts['missing_groups'] and
                all(previous['records'][row['ordinal']]['input_sha256'] == row['input_sha256']
                    for row in records if row['native_requestable']), 'Previously sealed seed census/input identity changed.')
            return {key: previous[key] for key in ('requested_groups', 'seeded_groups', 'missing_groups',
                'newly_seeded_groups', 'already_present_exact_groups', 'native_qualified_seeded', 'unknown_seeded', 'matched_by_branch')} | {
                    'receipt': _binding(receipt_path), 'native_started': False, 'reused_seed_receipt': True}
        receipt = {'kind': KIND, 'status': 'exact_saved_native_seeded', 'plan': plan_binding,
            'request': request_binding, 'store_identity': identity, 'source_prefix_bindings': seals,
            'original_sources': [{'files': source['files']} for source in sources],
            'declared_histories': len(plan['histories']), 'not_native_requestable': counts['not_native_requestable'],
            **{key: counts[key] for key in ('requested_groups', 'seeded_groups', 'missing_groups', 'remaining_native_groups',
                'newly_seeded_groups', 'already_present_exact_groups', 'native_qualified_seeded', 'unknown_seeded')},
            'matched_by_branch': dict(branch_counts), 'records': records,
            'native_response_identity': plan['native_response_identity'], 'native_started': False,
            'producer': _binding(Path(__file__).resolve()),
            'scope': 'Exact canonical injection-group byte identity only. Source stores and failures remain read-only; native event/signals copied by Store.append. Target store remains open for the unchanged collect stage. No old weights/scores, physical draws, worker or new fields are supplied.'}
        integral.write_new(receipt_path, receipt)
    return {key: receipt[key] for key in ('requested_groups', 'seeded_groups', 'missing_groups',
        'newly_seeded_groups', 'already_present_exact_groups', 'native_qualified_seeded', 'unknown_seeded', 'matched_by_branch')} | {
            'receipt': _binding(receipt_path), 'native_started': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source-complete', type=Path, action='append', required=True)
    args = parser.parse_args()
    print(json.dumps(seed(args.output, [_binding(path) for path in args.source_complete]), allow_nan=False))


if __name__ == '__main__':
    main()
