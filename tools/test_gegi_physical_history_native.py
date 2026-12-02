"""Physical-history identity, timing, weights and existing native/ADC interfaces."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import gegi_physical_history_native as bridge
from test_gegi_adc_selection_response import CHANNEL_GEOMETRY
from test_gegi_pulse_stream import pulse


def physical_measure():
    histories = []
    for i, (branch, weight, unknown, requestable) in enumerate((
            ('absorption', .004, 0., True), ('escape', .006, 0., True),
            ('absorption', .002, 0., False), ('escape', 0., .008, True))):
        histories.append({'history_id': f'original-row-{i//2}:{branch}', 'source_id': 'source_trial2',
            'seed': 2026120242, 'sobol_row_index': i//2, 'incident_keV': 1173.228, 'branch': branch,
            'status': 'unknown_exit_rate' if unknown else 'weighted_known_history', 'native_requestable': requestable,
            'first_mm': [0., 0., 0.], 'second_mm': [1., 0., 0.],
            'deposited_energies_keV': [180., 993.228 if branch == 'absorption' else 400.],
            'intermediate_keV': 993.228, 'outgoing_keV': 0. if branch == 'absorption' else 593.228,
            'interaction_offsets_ns': [0., 1./bridge.C_MM_PER_NS],
            'proposal_weight': weight, 'per_emitted_photon_weight': weight/2,
            'unresolved_proposal_weight': unknown, 'per_emitted_photon_unknown_weight': unknown/2})
    return {'kind': bridge.MEASURE_KIND, 'proposal_count': 2, 'histories': histories,
            'compact_census': {'proposal_rows': [0, 1], 'zero_weight_rows': []}}


def request_stub(output, count, **options):
    assert options == {'response_mode': 'native_signals_only_v1',
        'event_id_policy': bridge.native.mixed.STREAMING_EVENT_ID_POLICY,
        'drift_cap_ns': 1000., 'corrected_native': True}
    path = output/'native-request.json'
    bridge.W.write(path, {'selection': {'threads': 1, 'primary_count': count},
        'response_mode': options['response_mode'], 'field_cache': {'sha256': 'cache'},
        'model_ref': 'models/GeGI_3D.yaml', 'model_sha256': bridge.W.sha(bridge.W.ROOT/'models/GeGI_3D.yaml'),
        'numerics': {'field_policy': 'reuse-only', 'drift_cap_ns': 1000., 'analytic_semiconductor_boundary': True}})
    return path


IDENTITY = {'drift_precision_bits': 64, 'analytic_semiconductor_boundary': True, 'source_sha256': {'native': 'frozen'}}


class FakeMonitor:
    def __init__(self, output): self.data = {}; self.pids = {}
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def sample(self): pass


class FakeWorker:
    instances = []
    fail_ordinal = None

    def __init__(self, request, spool):
        self.process = SimpleNamespace(pid=12345); self.calls = []; self.closed = False
        self.__class__.instances.append(self)

    def start(self):
        return {'channels': CHANNEL_GEOMETRY, 'new_field_solve': False, 'field_cache_sha256': 'cache',
            'fields': {'precision_bits': 64, 'drift_precision_bits': 64},
            'native_boundary_policy': {'analytic_semiconductor_boundary': True}, 'source_code_sha256': {'native': 'frozen'}}

    def process_group(self, group, store):
        ordinal = group['event_id']; digest = bridge.storage.sha(bridge.storage.encoded(group))
        self.calls.append(ordinal)
        if ordinal == self.fail_ordinal:
            raise ValueError('Synthetic worker protocol failure; do not hide this history')
        if store.has(ordinal, 0, digest):
            return store.read(ordinal, 0)[0]
        failed = ordinal == 1
        event = {'event_id': ordinal, 'group_id': 0, 'status': 'native_failed' if failed else 'completed',
            'input_event_sha256': digest, 'input_group': group, 'input_steps': group['steps'],
            'steps': [{**step, 'endpoints': [{'status': 'contact', 'contact_ids': [contact], 'step_limit_reached': False}
                        for contact in (3, 24)]} for step in group['steps']]}
        signals = None if failed else pulse((3, 24), sum(s['energy_keV'] for s in group['steps']))
        event.update(response_mode='native_signals_only_v1', readout_summary=None,
            readout_status='native_unavailable' if failed else 'shared_readout_pending',
            channels=None if failed else [{'contact_id': cid, 'wiring_factor': 1 if cid <= 17 else -1,
                'final_induced_keV': signal['signed_induced_keV'][-1],
                'final_wired_induced_keV': (1 if cid <= 17 else -1)*signal['signed_induced_keV'][-1]}
                for cid, signal in signals.items()])
        store.append(ordinal, 0, event, signals, digest)
        return store.read(ordinal, 0)[0]

    def close(self): self.closed = True


class PhysicalNativeBridgeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=bridge.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.measure_path = self.root/'physical-histories.json'; self.measure = physical_measure()
        geometry = self.root/'geometry.gdml'
        geometry.write_text('''<gdml><structure>
            <volume name="germanium"><materialref ref="G4_Ge"/></volume>
            <volume name="cryostat_vacuum"><physvol><volumeref ref="germanium"/>
              <position unit="mm" x="0" y="0" z="26.400000000000002"/>
              <rotation unit="deg" x="0" y="0" z="0"/></physvol></volume>
            <volume name="world"><physvol><volumeref ref="cryostat_vacuum"/>
              <position unit="mm" x="0" y="0" z="-26.400000000000002"/></physvol></volume>
            </structure><setup><world ref="world"/></setup></gdml>''', encoding='utf-8')
        self.measure['bindings'] = {'geometry': bridge.binding(geometry)}
        bridge.W.write(self.measure_path, self.measure); self.output = self.root/'native'
        FakeWorker.instances = []; FakeWorker.fail_ordinal = None

    def prepare(self):
        with patch.object(bridge.native.mixed, 'native_request', side_effect=request_stub), \
                patch.object(bridge.native.response, 'ResidentWorker', side_effect=AssertionError('Prepare launched a worker')):
            return bridge.prepare(self.output, self.measure_path)

    def collect(self):
        with patch.object(bridge.native.response, 'ResidentWorker', FakeWorker), \
                patch.object(bridge.admission, 'native_response_identity', return_value=IDENTITY), \
                patch.object(bridge, 'Monitor', FakeMonitor), patch.object(bridge, 'available_memory', return_value=123456):
            return bridge.collect(self.output)

    def test_exact_deposits_keep_flight_offset_and_history_id_separate_from_native_ordinal(self):
        history = self.measure['histories'][1]; group = bridge.injection_group(history, 17)
        self.assertEqual(group['event_id'], 17)
        self.assertEqual(group['history_id'], 'original-row-0:escape')
        self.assertEqual(group['branch'], 'escape')
        self.assertEqual([s['raw_row_index'] for s in group['steps']], [0, 1])
        self.assertEqual([s['time_ns'] for s in group['steps']], history['interaction_offsets_ns'])
        self.assertEqual([s['energy_keV'] for s in group['steps']], [180., 400.])
        self.assertEqual([s['position_mm'] for s in group['steps']], [history['first_mm'], history['second_mm']])
        self.assertNotIn(8117.3, [s['time_ns'] for s in group['steps']])

    def test_prepare_freezes_original_measure_and_corrected_request_without_a_worker(self):
        summary = self.prepare(); plan = bridge.W.read(self.output/'plan.json')
        self.assertFalse(summary['native_started'])
        self.assertEqual(summary['requested_native_groups'], 3)
        self.assertEqual(plan['histories'], self.measure['histories'])
        self.assertEqual(plan['proposal_count'], 2)
        self.assertEqual(plan['measure']['sha256'], bridge.W.sha(self.measure_path))
        self.assertEqual(plan['adc']['noise_draws'], 4)
        self.assertEqual(plan['adc']['first_interaction_onset_ns'], 8117.3)
        self.assertEqual(plan['adc']['adc_phase_ns'], .7)
        self.assertEqual(plan['adc']['live_time_ns'], 16000.)
        self.assertEqual(plan['coordinate_evidence']['status'], 'verified_exact_identity')
        self.assertTrue(plan['coordinate_evidence']['positions_copied_without_transform'])

    def test_actual_rehashed_world_translation_cannot_be_assumed_native_identity(self):
        geometry = self.root/'geometry.gdml'
        geometry.write_text(geometry.read_text().replace('z="-26.400000000000002"', 'z="-25.400000000000002"'))
        self.measure['bindings']['geometry'] = bridge.binding(geometry)
        bridge.W.write(self.measure_path, self.measure)
        with self.assertRaisesRegex(bridge.W.ControlError, 'do not assume coordinate identity'):
            self.prepare()

    def test_stage_boundary_rejects_renormalized_weights_wrong_time_and_duplicate_ids(self):
        for change in ('weight', 'time', 'duplicate'):
            document = copy.deepcopy(self.measure)
            if change == 'weight': document['histories'][0]['per_emitted_photon_weight'] = 1.
            if change == 'time': document['histories'][0]['interaction_offsets_ns'][1] = 8117.3
            if change == 'duplicate': document['histories'][1]['history_id'] = document['histories'][0]['history_id']
            with self.subTest(change=change), self.assertRaises(bridge.W.ControlError):
                bridge.checked_measure(document)

    def test_collect_retains_native_failures_and_unrequestable_rows_with_unnormalized_unknown_mass(self):
        self.prepare(); complete = self.collect()
        self.assertEqual([r['history_id'] for r in complete['records']], [h['history_id'] for h in self.measure['histories']])
        self.assertEqual([r['native_event_ordinal'] for r in complete['records']], [0, 1, 2, 3])
        self.assertEqual([r['qualified'] for r in complete['records']], [True, False, False, True])
        self.assertEqual(FakeWorker.instances[0].calls, [0, 1, 3])
        self.assertTrue(FakeWorker.instances[0].closed)
        census = complete['weighted_census']
        self.assertAlmostEqual(census['known_per_emitted_photon_weight'], .006)
        self.assertAlmostEqual(census['native_available_per_emitted_photon_weight'], .002)
        self.assertAlmostEqual(census['native_unavailable_per_emitted_photon_weight'], .004)
        self.assertAlmostEqual(census['physical_unresolved_per_emitted_photon_weight'], .004)
        self.assertAlmostEqual(census['unknown_response_per_emitted_photon_weight'], .008)
        again = self.collect()
        self.assertEqual(again, complete)
        self.assertEqual(len(FakeWorker.instances), 1)

    def test_export_reuses_existing_store_and_selector_loader_without_duplicate_waveforms(self):
        self.prepare(); self.collect(); summary = bridge.export(self.output)
        index = bridge.W.read(self.output/'adc-response/plan.json')
        self.assertEqual(index['kind'], 'gegi_physical_adc_history_index_v1')
        self.assertEqual([r['status'] for r in index['histories']], ['available', 'unknown_native', 'unknown_native', 'available'])
        self.assertEqual(summary['declared_trials'], 8)
        self.assertFalse(summary['native_started']); self.assertFalse(summary['readout_started'])
        self.assertEqual(index['physical_histories']['sha256'], bridge.W.sha(self.measure_path))
        for ordinal in (0, 3):
            row = index['histories'][ordinal]
            doc = bridge.W.read(bridge.selection._bound(row['history']))
            declared = bridge.W.read(bridge.selection._bound(row['trials']))
            self.assertEqual([t['noise_seed'] for t in declared], [bridge.DEFAULT_NOISE_SEED_BASE+ordinal*100+i for i in range(4)])
            self.assertEqual(declared[0]['trial_id'], row['history_id']+':noise-0')
            self.assertEqual(len(doc['components']), 1)
            self.assertEqual(doc['components'][0]['onset_ns'], 8117.3)
            self.assertEqual(doc['components'][0]['scale'], 1.)
            self.assertEqual(doc['physical_history'], self.measure['histories'][ordinal])
            self.assertEqual([r['site_index'] for r in doc['native_site_mapping']], [0, 1])
            components, channels, provenance = bridge.selection.load_history(doc)
            self.assertEqual(len(components), 1); self.assertEqual(channels, CHANNEL_GEOMETRY)
            self.assertEqual(provenance['native_store']['ref'], bridge.binding(self.output/'native.sqlite')['ref'])
            self.assertEqual(components[0]['event_id'], ordinal)
        self.assertTrue(all(path.suffix == '.json' for path in (self.output/'adc-response').rglob('*') if path.is_file()))
        self.assertIsNone(index['histories'][1]['history'])
        self.assertIsNone(index['histories'][2]['trials'])

    def test_worker_protocol_failure_is_not_hidden_and_prior_groups_resume_exactly(self):
        self.prepare(); FakeWorker.fail_ordinal = 1
        with self.assertRaisesRegex(ValueError, 'protocol failure'):
            self.collect()
        self.assertFalse((self.output/'native-complete.json').exists())
        self.assertTrue(FakeWorker.instances[0].closed)
        error = json.loads((self.output/'native-failures.jsonl').read_text())
        self.assertEqual(error['completed_histories'], 1)
        FakeWorker.fail_ordinal = None
        complete = self.collect()
        self.assertTrue(complete['records'][0]['reused_saved_group'])
        self.assertFalse(complete['records'][1]['reused_saved_group'])
        self.assertEqual(complete['weighted_census']['declared_histories'], 4)

    def test_changed_bound_measure_or_completed_store_blocks_export(self):
        self.prepare(); self.collect()
        with (self.output/'native.sqlite').open('ab') as stream: stream.write(b'changed')
        with self.assertRaisesRegex(bridge.W.ControlError, 'Completed physical native evidence'):
            bridge.export(self.output)


if __name__ == '__main__':
    unittest.main()
