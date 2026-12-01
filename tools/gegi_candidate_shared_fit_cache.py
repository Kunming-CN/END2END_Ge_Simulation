"""One durable SQLite row per completed shared-strip candidate fit."""

import hashlib
import json
from pathlib import Path
import sqlite3


KIND = 'gegi_candidate_shared_fit_cache_v1'
CACHE_SOURCES = tuple('tools/'+name+'.py' for name in (
    'gegi_candidate_shared_fit_cache', 'gegi_candidate_shared_topology',
    'gegi_candidate_imaging', 'gegi_candidate_storage', 'gegi_adc_topology',
    'gegi_joint_two_site', 'gegi_joint_calibration', 'gegi_dual_source',
    'gegi_imaging', 'gegi_digital_readout', 'gegi_pulse_stream',
    'gegi_signal_reconstruction'))


def producer_identity():
    """Source identity usable by Control without importing numerical packages."""
    root = Path(__file__).resolve().parents[1]
    return {Path(name).name:hashlib.sha256((root/name).read_bytes()).hexdigest()
            for name in CACHE_SOURCES}


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def restored_row(body):
    """Restore the existing shared-row cell/order tuples and integer strip keys."""
    row = json.loads(body)
    allocation, fit = row['conditional_energy_allocation'], row['fit']
    if 'cells' in allocation:
        allocation['cells'] = [tuple(cell) for cell in allocation['cells']]
    if 'measured_strip_slow_keV' in allocation:
        allocation['measured_strip_slow_keV'] = {int(k):v for k,v in allocation['measured_strip_slow_keV'].items()}
    for key in ('cells', 'missing_cells'):
        if key in fit:
            fit[key] = [tuple(cell) for cell in fit[key]]
    for order in fit.get('conditional_orders', ()):
        order['site_index_order'] = tuple(order['site_index_order'])
    return row


class FitCache:
    def __init__(self, path, binding):
        path = Path(path)
        new = not path.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        metadata = encoded(dict(kind=KIND, binding=binding))
        try:
            if new:
                self.db.execute('PRAGMA journal_mode=DELETE')
                with self.db:
                    self.db.execute('CREATE TABLE metadata (singleton INTEGER PRIMARY KEY, body BLOB NOT NULL)')
                    self.db.execute('CREATE TABLE fits (trigger_id INTEGER PRIMARY KEY, record_sha256 TEXT NOT NULL, '
                                    'adc_sha256 TEXT, result BLOB NOT NULL, result_sha256 TEXT NOT NULL)')
                    self.db.execute('INSERT INTO metadata VALUES (1,?)', (metadata,))
            else:
                previous = self.db.execute('SELECT body FROM metadata WHERE singleton=1').fetchone()
                if previous != (metadata,):
                    raise ValueError('Shared-fit cache belongs to different acquisition, calibration or fit producers; '
                                     'keep it and select a new cache path')
        except BaseException:
            self.db.close()
            raise

    def get(self, trigger, record_sha, adc_sha):
        found = self.db.execute('SELECT record_sha256,adc_sha256,result,result_sha256 FROM fits WHERE trigger_id=?',
                                (trigger,)).fetchone()
        if found is None:
            return None
        record, adc, body, digest = found
        if (record,adc) != (record_sha,adc_sha) or hashlib.sha256(body).hexdigest() != digest:
            raise ValueError(f'Cached shared fit differs from original candidate {trigger}')
        row = restored_row(body)
        if (row['original_trigger_id'],row['archive_record_sha256'],row['archive_adc_sha256']) != (trigger,record_sha,adc_sha):
            raise ValueError(f'Cached shared fit identity differs at trigger {trigger}')
        return row

    def put(self, row):
        body = encoded(row)
        with self.db:
            self.db.execute('INSERT INTO fits VALUES (?,?,?,?,?)',
                (row['original_trigger_id'],row['archive_record_sha256'],row['archive_adc_sha256'],
                 body,hashlib.sha256(body).hexdigest()))

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
