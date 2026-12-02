"""Measured same-ray source change reuses both preparers with new physical inputs."""
from contextlib import contextmanager
from copy import deepcopy
import gzip
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_source_distance as distance
import gegi_candidate_latent_prepare as preparation
import gegi_candidate_latent_integral as integral
import gegi_geometry_history_proposal as geometry
import gegi_kn_history_proposal as kn
import gegi_conditional_normalization as normalization
import gegi_passive_source as passive
import test_gegi_candidate_latent_prepare as guided_fixtures
import test_gegi_geometry_history_proposal as geometry_fixtures
from test_gegi_digital_readout import CHANNELS


class TrackedSourceModel(passive.SourceModel):
    def __init__(self, asset, layout, coefficients):
        super().__init__(asset, layout, coefficients, {'scope': 'Synthetic interface coefficients only'})
        self.evaluations = []

    def log_transmission(self, source, targets, energy):
        self.evaluations.append((list(source), list(targets), energy))
        return super().log_transmission(source, targets, energy)


class SourceAwareDensity:
    def __init__(self):
        self.states = []; self.tables = []; self.evaluations = []

    @staticmethod
    def cosine(source, first, second):
        incoming = np.asarray(first)-source; outgoing = np.asarray(second)-first
        return float(np.dot(incoming, outgoing)/np.linalg.norm(incoming)/np.linalg.norm(outgoing))

    def first_compton_state(self, source, first, second, incident):
        self.states.append((list(source), list(first), list(second), incident))
        self.last_first = first
        return {'first_scatter_cosine': self.cosine(source, first, second)}

    def conditional_atoms(self, kernel, incident, cosine, *, model=None):
        self.tables.append(cosine); zero_first = int(self.last_first[0]) == 6
        masses = (.25+.02*cosine, .75-.02*cosine)
        return {'status': 'available', 'angular_density_per_sr': .1, 'conditional_mass': 1.,
            'atoms': [{'atom_index': index, 'intermediate_keV': incident if zero_first else 500.+100.*index,
                'first_deposit_keV': 0. if zero_first else incident-(500.+100.*index),
                'conditional_atom_mass': mass} for index, mass in enumerate(masses)]}

    def evaluate(self, **settings):
        self.evaluations.append(settings)
        source, first, second = settings['source_mm'], settings['first_mm'], settings['second_mm']
        cosine = self.cosine(source, first, second)
        mass = (.25+.02*cosine, .75-.02*cosine)[settings['atom_index']]
        log_transmission = float(settings['source_model'].log_transmission(source, first, settings['incident_keV']))
        transmission = math.exp(log_transmission); slot = int(first[0])
        if slot in (1, 7):
            value = guided_fixtures.branch_value('declared_physical_zero', zero=True)
            return {'absorption': value, 'escape': value}
        if slot == 2:
            value = guided_fixtures.branch_value('declared_bounded_unknown', unknown=5.*mass*transmission)
            return {'absorption': value, 'escape': value}
        if slot == 3:
            value = guided_fixtures.branch_value('declared_unbounded_unknown', unbounded=True)
            return {'absorption': value, 'escape': value}
        return {'absorption': guided_fixtures.branch_value('computed', known=2.*mass*transmission),
            'escape': guided_fixtures.branch_value('declared_escape_zero', zero=True) if slot == 5 else
                guided_fixtures.branch_value('computed', known=4.*mass*transmission)}


class SourceDistanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=preparation.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.reference = self.root/'original-guided'; self.declaration = self.root/'source-distance.json'
        self.guided_output = self.root/'new-guided'; self.kn_output = self.root/'new-kn'
        self.asset, self.layout = passive.canonical_geometry(); self.contexts = []
        self.geometry_sampler = geometry.sample_stratum
        self.fit = guided_fixtures.fit_fixture()
        self.fit.update(kind=preparation.proposal.KIND+'_fit', case_id='trigger4',
            position_frame='canonical_native_detector_local_mm', full_parameter_order=preparation.proposal.PARAMETERS)
        observation = self.root/'observation.json'; preparation.W.write(observation, {'kind': 'synthetic_measured_ADC'})
        codes = self.root/'adc.npz'; np.savez_compressed(codes, **{'4': np.zeros((34, 3), dtype=np.int16)})
        ready = self.root/'native-ready.json'; preparation.W.write(ready, {'channels': CHANNELS})
        native_plan = self.root/'fit-plan.json'
        preparation.W.write(native_plan, {'native_response_identity': {'model': 'unchanged unit native identity'}})
        native_run = self.root/'RUN_COMPLETE.json'
        preparation.W.write(native_run, {'artifacts': {'native-ready.json': preparation.W.sha(ready)}})
        self.fit['source_adc_identity'] = {'file_binding': self.bind(codes),
            'input_binding': {'candidate_observation': self.bind(observation)}, 'voltage_window_sha256': 'unit_adc_identity'}
        fits = {'plan_sha256': preparation.W.sha(native_plan), 'native_run_sha256': preparation.W.sha(native_run),
            'fits': [{'case_id': 'trigger4', 'original_trigger_id': 4,
                'parameter_order': preparation.proposal.PARAMETERS, 'parameters': self.fit['mean'],
                'alternatives': [{'parameter_names': preparation.proposal.PARAMETERS, 'parameters': self.fit['mean']}],
                'source_adc_identity': self.fit['source_adc_identity']}]}
        fit_path = self.root/'measured-fits.json.gz'
        with gzip.open(fit_path, 'wt', encoding='utf-8') as stream:
            json.dump(fits, stream)
        complete = self.root/'fit-complete.json'
        preparation.W.write(complete, {'fits_sha256': preparation.W.sha(fit_path),
            'plan_sha256': preparation.W.sha(native_plan), 'native_run_sha256': preparation.W.sha(native_run)})
        self.fit['bindings'] = {'final_fit': self.bind(fit_path), 'fit_complete': self.bind(complete),
            'native_plan': self.bind(native_plan), 'native_run': self.bind(native_run), 'adc': self.bind(codes)}
        self.observation = {'original_trigger_id': 4, 'document': self.bind(observation), 'codes_file': self.bind(codes),
            'bindings': {'original_trigger_id': 4, 'original_ADC': self.bind(codes)}}
        self.experiment = guided_fixtures.experiment_fixture()
        self.experiment['proposal']['component_counts'] = [2, 6]
        self.experiment['physical_inputs'] = {'geometry': self.bind(observation)}
        self.experiment_path = self.root/'original-experiment.json'; preparation.W.write(self.experiment_path, self.experiment)
        with self.execution():
            preparation.prepare(self.reference, self.experiment_path)
        self.reference_plan = preparation.W.read(self.reference/'plan.json')
        self.original_bytes = {path: path.read_bytes() for path in self.root.rglob('*') if path.is_file()}
        self.contexts = []

    @staticmethod
    def bind(path):
        return preparation.proposal.binding(path)

    def physical_context(self, experiment):
        coefficients = {name: {line: rate for line in experiment['incident_lines_keV']}
            for name, rate in (('G4_Al', .01), ('G4_AIR', .001))}
        model = TrackedSourceModel(self.asset, self.layout, coefficients); density = SourceAwareDensity()
        normals, offsets = geometry_fixtures.crystal_box(half=(10., 10., 10.))
        context = {'density': density, 'kernel': {},
            'crystal': (np.vstack((normals, [1., 1., 0.])), np.r_[offsets, 10.]),
            'rate_at': None, 'outgoing_total': None, 'coefficient_support_keV': (1., 2000.),
            'source_model': model, 'angular_models': {line: None for line in experiment['incident_lines_keV']},
            'producer_paths': [], 'basis': 'synthetic interface rates', 'source_description': model.describe()}
        self.contexts.append((deepcopy(experiment['source_mm']), context))
        return context

    @contextmanager
    def execution(self):
        def guided_samples(model, count, seed, **settings):
            result = guided_fixtures.fixed_samples(model, count, seed, **settings)
            result['stratum'].update(source_mm=list(settings['source_mm']), rng='NumPy PCG64')
            return result
        def kn_samples(model, count, seed, **settings):
            return geometry_fixtures.declared_samples(self.geometry_sampler, model, count, seed, **settings)
        with patch.object(preparation.proposal, 'load_fit', return_value=self.fit), \
                patch.object(preparation, 'load_measured_observation', return_value=(self.observation, np.array([-80., -60., 0.]))), \
                patch.object(preparation, 'load_physical_context', side_effect=self.physical_context), \
                patch.object(preparation.proposal, 'sample_stratum', side_effect=guided_samples), \
                patch.object(geometry, 'sample_stratum', side_effect=kn_samples):
            yield

    def declare(self):
        with self.execution():
            return distance.declare(self.declaration, self.reference)

    def guided_experiment(self):
        declared = self.declare(); experiment = deepcopy(self.experiment)
        experiment.update(source_mm=declared['source_mm'], source_declaration=self.bind(self.declaration),
            source_distance_producer=self.bind(Path(distance.__file__)), seeds=list(range(2026124000, 2026124004)))
        path = self.root/'new-guided-experiment.json'; preparation.W.write(path, experiment)
        return path, experiment

    def prepare_guided(self):
        path, experiment = self.guided_experiment()
        with self.execution():
            result = distance.prepare(self.guided_output, path, self.reference, self.declaration, proposal='guided')
        return result, experiment

    def assert_originals_unchanged(self):
        self.assertEqual({path: path.read_bytes() for path in self.original_bytes}, self.original_bytes)

    def test_declaration_uses_sealed_measured_reference_and_doubles_canonical_same_ray(self):
        declared = self.declare()
        self.assertEqual(declared['source_mm'], [119., 26., -51.])
        self.assertEqual(declared['reference_fitted_vertex_mm'], self.fit['mean'][:3])
        self.assertEqual(declared['base_source_mm'], self.experiment['source_mm'])
        self.assertAlmostEqual(declared['source_distance_mm'], 2.*declared['base_distance_mm'], places=12)
        self.assertAlmostEqual(declared['same_ray_residual'], 0., places=14)
        self.assertTrue(declared['both_photon_orders_retained'])
        self.assertTrue(declared['source_admissible']); self.assertFalse(declared['native_started'])
        self.assertFalse(declared['noise_drawn']); self.assertEqual(declared['physical_inputs'], self.experiment['physical_inputs'])
        before = self.declaration.read_bytes(); self.assertEqual(self.declare(), declared)
        self.assertEqual(self.declaration.read_bytes(), before)
        self.assert_originals_unchanged()

    def test_real_sealed_fit_checks_reject_changed_vertex_or_coordinate_frame(self):
        self.assertEqual(distance._sealed_fit(self.reference_plan), self.fit)
        for field in ('mean', 'position_frame'):
            with self.subTest(field=field):
                changed = deepcopy(self.reference_plan)
                if field == 'mean':
                    changed['fit']['mean'][0] += 1.
                else:
                    changed['fit']['position_frame'] = 'world_coordinates_mm'
                with self.assertRaises(Exception):
                    distance._sealed_fit(changed)
        self.assert_originals_unchanged()

    def test_derived_source_requires_actual_canonical_domain_acceptance(self):
        with self.execution(), patch.object(TrackedSourceModel, 'admissible', return_value=False), self.assertRaises(Exception):
            distance.declare(self.declaration, self.reference)
        self.assertFalse(self.declaration.exists()); self.assert_originals_unchanged()

    def test_both_preparers_use_new_source_for_state_atoms_passive_target_and_exact_weights(self):
        _, guided_experiment = self.prepare_guided()
        kn_experiment = deepcopy(guided_experiment)
        kn_experiment.update(samples_per_stratum=6, seeds=list(range(2026124100, 2026124104)))
        kn_experiment['proposal'] = {'kind': kn.KIND, 'component_counts': [6],
            'energy_seeds': list(range(2026124200, 2026124204))}
        path = self.root/'new-kn-experiment.json'; preparation.W.write(path, kn_experiment)
        with self.execution():
            distance.prepare(self.kn_output, path, self.guided_output, self.declaration, proposal='kn')
        for output, count in ((self.guided_output, 8), (self.kn_output, 6)):
            _, plan = integral.checked(output)
            self.assertEqual(plan['source_mm'], [119., 26., -51.])
            for key in ('kind', 'original_trigger_id', 'bindings', 'source_adc_identity', 'position_frame'):
                self.assertEqual(plan['fit'][key], self.fit[key])
            if output == self.guided_output:
                self.assertEqual(plan['fit']['mean'], self.fit['mean'])
            self.assertEqual(plan['physical_inputs'], self.experiment['physical_inputs'])
            self.assertEqual(len(plan['histories']), 4*count)
            self.assertEqual([row['ordinal'] for row in plan['histories']], list(range(4*count)))
            self.assertEqual(len({row['history_id'] for row in plan['histories']}), 4*count)
            self.assertEqual([row['proposal_count'] for row in plan['strata']], [count]*4)
            for stratum in plan['strata']:
                rows = [row for row in plan['histories'] if row['stratum_id'] == stratum['stratum_id']]
                self.assertEqual(rows[1]['status'], 'physical_zero')
                self.assertTrue(rows[2]['physical_unknown']); self.assertTrue(rows[3]['physical_unknown'])
                self.assertIsNone(rows[3]['log_unknown_importance_upper_bound_before_draw_average'])
                for index in (0, 2):
                    row = rows[index]; cosine = SourceAwareDensity.cosine(plan['source_mm'], row['r1_mm'], row['r2_mm'])
                    expected_mass = (.25+.02*cosine, .75-.02*cosine)[row['atom']['atom_index']]
                    self.assertAlmostEqual(row['q_atom_mass'], expected_mass, places=14)
                    self.assertAlmostEqual(row['logq_atom'], math.log(expected_mass), places=14)
                    physical = row['physical_branch_density']
                    physical_log = physical['log_unknown_density_upper_bound'] if index == 2 else physical['log_density_per_emitted_photon']
                    expected = physical_log-row['logq_continuous']-math.log(expected_mass)+math.log(stratum['line_mass'])+math.log(1./60.)
                    expected += row.get('log_allocation_importance_factor', 0.)
                    key = 'log_unknown_importance_upper_bound_before_draw_average' if index == 2 else 'log_importance_weight_before_draw_average'
                    self.assertAlmostEqual(row[key], expected, places=12)
        populated = [(source, context) for source, context in self.contexts if context['density'].states]
        self.assertEqual(len(populated), 2)
        for source, context in populated:
            self.assertEqual(source, [119., 26., -51.]); density = context['density']
            self.assertEqual(len(density.states), len(density.tables))
            for state, cosine in zip(density.states, density.tables, strict=True):
                self.assertEqual(state[0], source)
                self.assertAlmostEqual(cosine, SourceAwareDensity.cosine(*state[:3]), places=14)
            self.assertTrue(context['source_model'].evaluations)
            for settings in density.evaluations:
                self.assertEqual(settings['source_mm'], source)
                self.assertIs(settings['source_model'], context['source_model'])
            self.assertTrue(all(value[0] == source for value in context['source_model'].evaluations))
        self.assert_originals_unchanged()

    def test_source_fit_and_physical_inputs_cannot_be_silently_overridden(self):
        path, experiment = self.guided_experiment()
        for field in ('source', 'physical_inputs', 'proposal'):
            with self.subTest(field=field):
                changed = deepcopy(experiment)
                if field == 'source':
                    changed['source_mm'] = self.experiment['source_mm']
                elif field == 'physical_inputs':
                    changed['physical_inputs'] = {}
                else:
                    changed['proposal']['df'] = 7.
                preparation.W.write(path, changed)
                with self.execution(), self.assertRaises(Exception):
                    distance.prepare(self.root/f'rejected-{field}', path, self.reference, self.declaration, proposal='guided')
        changed = preparation.W.read(self.declaration); changed['source_mm'][0] += 1.
        preparation.W.write(self.declaration, changed)
        with self.assertRaises(Exception):
            distance._checked_declaration(self.declaration)
        self.assert_originals_unchanged()

    def test_new_source_cannot_pool_with_original_or_use_old_source_as_KN_reference(self):
        _, experiment = self.prepare_guided(); _, moved = integral.checked(self.guided_output)
        original_signature = normalization.lane_signature(self.reference_plan, self.experiment)
        moved_signature = normalization.lane_signature(moved, experiment)
        batches = [{'plan': plan, 'signature': signature, 'common': {'source_mm': plan['source_mm']},
            'bindings': {'plan': self.bind(path/'plan.json')}, 'seed_streams': []}
            for plan, signature, path in ((self.reference_plan, original_signature, self.reference),
                (moved, moved_signature, self.guided_output))]
        with patch.object(normalization.stability, 'pooled_summary', side_effect=AssertionError('Pooled different source targets')), \
                self.assertRaises(Exception):
            normalization.pool_lane(batches)
        experiment['proposal'] = {'kind': kn.KIND, 'component_counts': [8],
            'energy_seeds': list(range(2026124300, 2026124304))}
        path = self.root/'wrong-reference-kn.json'; preparation.W.write(path, experiment)
        with self.execution(), self.assertRaises(Exception):
            distance.prepare(self.root/'wrong-reference-kn', path, self.reference, self.declaration, proposal='kn')
        self.assert_originals_unchanged()


if __name__ == '__main__':
    unittest.main()
