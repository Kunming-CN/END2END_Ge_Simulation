"""Exact-node native responses on a declared complete ADC time window.

The caller owns the resident worker, writable Store, their native/model identity,
and their lifetime. ``old_sources`` contains explicitly bound sealed sources:
``{'source': Path, 'groups': forward_progress['groups'], 'channels': ready['channels'],
'injection_energy_keV': 500.}``. The caller verifies those files' hashes and that
their response identity matches the current worker before constructing this class.
Old stores are opened read-only; this adapter neither starts nor closes a worker.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import time

import numpy as np

import gegi_native_forward_refinement as F

W = F.W
ROLE = 'source_constrained_forward_response'


def node_key(cell, position):
    cell = tuple(cell); xyz = tuple(float(value) for value in position)
    W.require(len(cell) == 2 and all(type(value) is int for value in cell) and
              1 <= cell[0] <= 17 and 18 <= cell[1] <= 34 and
              len(xyz) == 3 and np.isfinite(xyz).all(),
              'Declare a finite native position and its two original contact IDs.')
    return cell, xyz


class SourceNativeResponses:
    """Return volts/keV with shape (34, len(times_ns)); retain exact-node failures.

    ``records`` lists this output's completed groups, including unavailable nodes.
    ``new_groups`` counts work committed during this instance, while
    ``restored_groups`` counts previously committed groups. A committed group is
    recovered from its own input metadata even if interruption preceded progress
    publication. Query order and resumed optimizer parameters do not assign IDs.
    """

    def __init__(self, worker, store, channels, output, monitor, times_ns, *, old_sources=()):
        self.worker = worker; self.store = store; self.channels = channels
        self.output = Path(output).resolve(); self.monitor = monitor
        self.times = np.asarray(times_ns, dtype=float).copy()
        W.require(self.times.ndim == 1 and len(self.times) > 0 and
                  np.isfinite(self.times).all() and np.all(np.diff(self.times) > 0),
                  'Use the original finite increasing complete ADC sample times.')
        self.times.setflags(write=False)
        W.require(Path(store.path).resolve() == self.output/'native.sqlite',
                  'Use this output directory\'s own writable native store.')
        self.cache = {}; self.unavailable = {}; self.records = []
        self.old = {}; self.old_used = {}; self.old_hits = Counter(); self.source_census = []
        self.new_groups = 0; self.restored_groups = 0
        self._restore()
        for source in old_sources:
            path = Path(source['source']).resolve()
            W.require(path != self.output and source['injection_energy_keV'] == F.native.ENERGY_KEV,
                      'Bind a distinct sealed source with the same native injection energy.')
            rows = source['groups']
            for row in rows:
                key = node_key(row['cell'], row['position_mm'])
                W.require(type(row['qualified']) is bool, 'Saved native qualification must remain explicit.')
                self.old.setdefault(key, (path, row, source['channels'], source['injection_energy_keV']))
            self.source_census.append({'source_ref': path.relative_to(W.ROOT).as_posix(),
                'declared_groups': len(rows), 'native_injection_energy_keV': source['injection_energy_keV']})

    def _read_node(self, store, event_id, group_id, cell, xyz, injection_energy, expected_digest=None):
        event, signals = store.read(event_id, group_id, with_signals=True)
        group = event['input_group']; digest = F.storage.sha(F.storage.encoded(group))
        steps = group['steps']
        W.require(group['event_id'] == event_id and group['group_id'] == group_id and
                  event['input_event_sha256'] == digest and store.has(event_id, group_id, digest) and
                  (expected_digest is None or digest == expected_digest) and len(steps) == 1 and
                  steps[0]['position_mm'] == list(xyz) and steps[0]['time_ns'] == 0. and
                  steps[0]['energy_keV'] == injection_energy,
                  'Saved native node input, position, time or injection energy changed.')
        qualified = bool(F.native.center.qualify_cell(event, signals, cell))
        return event, signals, digest, qualified

    def _record(self, event_id, cell, xyz, event, digest, qualified, **details):
        return {'event_id': event_id, 'group_id': 0, 'cell': list(cell), 'position_mm': list(xyz),
            'qualified': qualified, 'native_status': event['status'], 'input_sha256': digest,
            'native_injection_energy_keV': F.native.ENERGY_KEV, 'refinement_role': ROLE,
            **({'native_error': event['error']} if 'error' in event else {}), **details}

    def _retain(self, key, event, signals, record, channels):
        if record['qualified']:
            self.cache[key] = F.pulse.prepare_native(signals, channels, terminal_complete=True)
        else:
            self.unavailable[key] = record

    def _restore(self):
        progress_path = self.output/'forward-progress.json'
        progress = W.read(progress_path) if progress_path.exists() else {'groups': []}
        rows = {row['event_id']: row for row in progress['groups']}
        W.require(len(rows) == len(progress['groups']), 'Duplicate saved native progress identity.')
        keys = list(self.store.keys()); self.next_event_id = max((eid for eid, _ in keys), default=-1)+1
        for event_id, group_id in keys:
            W.require(group_id == 0, 'A point-response store must retain one group per native node.')
            event, _ = self.store.read(event_id, group_id)
            group = event['input_group']
            W.require(group.get('refinement_role') == ROLE and 'cell' in group,
                      'This response store lacks its declared source-fit node identity.')
            cell, xyz = key = node_key(group['cell'], group['steps'][0]['position_mm'])
            W.require(key not in self.cache and key not in self.unavailable,
                      'Duplicate exact native node in this response store.')
            prior = rows.pop(event_id, None)
            event, signals, digest, qualified = self._read_node(self.store, event_id, group_id,
                cell, xyz, F.native.ENERGY_KEV, None if prior is None else prior['input_sha256'])
            if prior is not None:
                W.require(node_key(prior['cell'], prior['position_mm']) == key and
                          prior['qualified'] is qualified,
                          'Saved native progress position, cell or qualification changed.')
                record = prior
            else:
                record = self._record(event_id, cell, xyz, event, digest, qualified,
                                      recovered_from_native_store=True, elapsed_seconds=None)
            self.records.append(record); self._retain(key, event, signals, record, self.channels)
        W.require(not rows, 'Native progress references a missing committed response.')
        self.restored_groups = len(self.records)
        if keys:
            self._publish()

    def _publish(self):
        W.write(self.output/'forward-progress.json', {'groups': self.records,
            'new_groups_this_activation': self.new_groups, 'restored_groups': self.restored_groups,
            'saved_groups': len(self.records)})

    def _load_old(self, key):
        source, prior, channels, energy = self.old[key]; cell, xyz = key
        event_id = prior['event_id']; group_id = prior.get('group_id', 0)
        store = F.native.open_store(source)
        try:
            W.require(store.db.execute('SELECT 1 FROM completion').fetchone() is not None,
                      'Only a sealed original response store may supply old native nodes.')
            event, signals, digest, qualified = self._read_node(store, event_id, group_id,
                cell, xyz, energy, prior['input_sha256'])
            W.require(qualified is prior['qualified'], 'Old native node qualification changed.')
            record = {**prior, 'group_id': group_id, 'source_ref': source.relative_to(W.ROOT).as_posix(),
                'native_status': event['status'], 'native_injection_energy_keV': energy,
                **({'native_error': event['error']} if 'error' in event else {})}
            self._retain(key, event, signals, record, channels)
            self.old_used[key] = record
        finally:
            store.close()

    def _new_node(self, key):
        cell, xyz = key; event_id = self.next_event_id
        group = {'event_id': event_id, 'group_id': 0, 'primary_time_ns': 0.,
            'group_origin_time_ns': 0., 'horizon_ns': 100000., 'refinement_role': ROLE, 'cell': list(cell),
            'steps': [{'raw_row_index': 0, 'position_mm': list(xyz), 'time_ns': 0.,
                       'energy_keV': F.native.ENERGY_KEV}]}
        digest = F.storage.sha(F.storage.encoded(group)); begun = time.perf_counter()
        self.worker.process_group(group, self.store)
        event, signals, _, qualified = self._read_node(self.store, event_id, 0,
            cell, xyz, F.native.ENERGY_KEV, digest)
        record = self._record(event_id, cell, xyz, event, digest, qualified,
                              elapsed_seconds=time.perf_counter()-begun, reused_saved_group=False)
        self.records.append(record); self.next_event_id += 1; self.new_groups += 1
        self._retain(key, event, signals, record, self.channels); self._publish()
        self.monitor.sample()

    def __call__(self, position, cell, onset):
        key = node_key(cell, position); onset = float(onset)
        W.require(np.isfinite(onset), 'Use a finite onset relative to the original trigger clock.')
        if key not in self.cache and key not in self.unavailable:
            if key in self.old:
                self._load_old(key)
            else:
                self._new_node(key)
        if key in self.old_used:
            self.old_hits[key] += 1
        if key in self.unavailable:
            raise F.NativePointUnavailable(self.unavailable[key])
        times = self.times-onset; active = times >= 0.; values = np.zeros((34, len(times)))
        values[:, active] = F.pulse._sample_pulse(self.cache[key], times[active])/F.native.ENERGY_KEV
        return values

    site_response = __call__

    def receipt(self):
        return {'old_sources': self.source_census, 'old_unique_nodes_used': len(self.old_used),
            'old_hits': [{'calls': self.old_hits[key], **row} for key, row in self.old_used.items()],
            'new_groups': self.new_groups, 'restored_groups': self.restored_groups,
            'saved_groups': len(self.records), 'native_unavailable_groups': sum(not row['qualified'] for row in self.records),
            'sample_time_from_trigger_ns': self.times.tolist()}
