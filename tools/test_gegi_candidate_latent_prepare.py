"""Fixed-N preparation, exact atom/q bookkeeping and retained zero/unknown rows."""
import copy
import math
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_candidate_latent_prepare as prepare


def experiment_fixture():
    return {'kind': prepare.EXPERIMENT_KIND, 'original_trigger_id': 4, 'source_mm': [60., 14., -24.],
        'incident_lines_keV': [1173.228, 1332.492], 'line_masses': [.5, .5], 'branches': ['absorption', 'escape'],
        'samples_per_stratum': 8, 'seeds': list(range(2026120260, 2026120264)),
        'proposal': {'df': 5., 'scale_multiplier': 1., 'permutation_masses': [.5, .5]},
        'first_interaction_onset_prior': {'bounds_ns': [-40., 20.], 'density_per_ns': 1./60.},
        'azimuth_samples': 32, 'physical_inputs': {}, 'source_choice': 'Bound measured profile; no truth input.',
        'scope': 'Synthetic interface test; no physics worker.'}


def fit_fixture():
    return {'mean': [1., 2., 3., 100., 4., 5., 6., 500., -3.], 'joint_metric': np.eye(9).tolist(),
        'covariance_eligibility': {'eligible': True}, 'original_trigger_id': 4}


def fixed_samples(model, count, seed, *, incident_keV, line_mass, source_mm, component_counts=None):
    rows = []
    for i in range(count):
        onset = 100. if i == 4 else -3.
        rows.append({'sample_id': f'{seed}:{i}', 'sample_index': i, 'branch': model['branch'],
            'incident_keV': incident_keV, 'line_mass': line_mass, 'r1_mm': [float(i), 1., 2.],
            'r2_mm': [float(i)+1., 2., 3.], 'second_deposit_keV': -1. if i == 5 else 200.,
            'onset_ns': onset, 'logq_continuous': .7, 'atom_uniform': .1 if i % 2 == 0 else .8,
            'latent_parameters': model['components'][0]['mean'],
            'sampling_site_permutation': [0, 1], 'sampled_component_index': 0})
    stratum = {'branch': model['branch'], 'incident_keV': incident_keV,
        'line_mass': line_mass, 'seed': seed, 'declared_samples': count}
    if component_counts is not None:
        counts = prepare.proposal.checked_component_counts(component_counts, count)
        stratum.update(sampling_design='fixed_component_counts', component_counts=counts,
                       component_masses=[component['mass'] for component in model['components']])
        for i, row in enumerate(rows):
            index = 0 if i < counts[0] else 1
            factor = count*model['components'][index]['mass']/counts[index]
            row.update(sampled_component_index=index, component_draw_index=i if index == 0 else i-counts[0],
                       allocation_importance_factor=factor, log_allocation_importance_factor=math.log(factor))
    return {'samples': rows, 'stratum': stratum, 'proposal_sha256': 'a'*64}


def branch_value(status, *, known=None, unknown=None, zero=False, unbounded=False):
    return {'status': status, 'density_per_emitted_photon': known if known is not None else 0. if zero else None,
            'log_density_per_emitted_photon': math.log(known) if known else None,
            'unknown_density_upper_bound': None if unbounded else unknown if unknown else 0.,
            'log_unknown_density_upper_bound': math.log(unknown) if unknown else None}


class FakeDensity:
    def first_compton_state(self, source, first, second, incident):
        return {'first_scatter_cosine': first[0]}

    def conditional_atoms(self, kernel, incident, cosine, *, model=None):
        zero_first = cosine == 6.
        atoms = [{'atom_index': i, 'intermediate_keV': incident if zero_first else 500.+i*100.,
                  'first_deposit_keV': 0. if zero_first else incident-(500.+i*100.), 'conditional_atom_mass': mass}
                 for i, mass in enumerate((.25, .75))]
        return {'status': 'available', 'atoms': atoms, 'conditional_mass': 1., 'angular_density_per_sr': .1}

    def evaluate(self, **kwargs):
        slot = int(kwargs['first_mm'][0]); mass = (.25, .75)[kwargs['atom_index']]
        if slot in (1, 7):
            result = branch_value('second_vertex_outside_ge' if slot == 7 else 'known_physical_zero', zero=True)
            return {'absorption': result, 'escape': result}
        if slot == 2:
            result = branch_value('unknown_exit_rate', unknown=5.*mass)
            return {'absorption': result, 'escape': result}
        if slot == 3:
            result = branch_value('unknown_coefficients', unbounded=True)
            return {'absorption': result, 'escape': result}
        return {'absorption': branch_value('computed', known=2.*mass),
                'escape': branch_value('zero_second_compton_kinematic_support', zero=True) if slot == 5 else
                          branch_value('computed', known=4.*mass)}


def context_fixture():
    return {'density': FakeDensity(), 'kernel': {}, 'crystal': 'synthetic', 'rate_at': lambda e: e,
        'outgoing_total': lambda e: e, 'coefficient_support_keV': (1., 2000.), 'source_model': None,
        'angular_models': {1173.228: None, 1332.492: None}, 'producer_paths': [], 'basis': 'synthetic', 'source_description': {}}


class HistoryPreparationTests(unittest.TestCase):
    def build(self, context=None):
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples):
            return prepare.build_histories(experiment_fixture(), fit_fixture(), context or context_fixture())

    def test_all_32_original_rows_and_line_outer_strata_survive_zero_and_unknown_support(self):
        histories, strata, _ = self.build()
        self.assertEqual(len(histories), 32); self.assertEqual(len({r['history_id'] for r in histories}), 32)
        self.assertEqual([r['stratum_id'] for r in strata], ['line-0:absorption', 'line-0:escape', 'line-1:absorption', 'line-1:escape'])
        self.assertEqual([r['seed'] for r in strata], list(range(2026120260, 2026120264)))
        self.assertTrue(all(r['proposal_count'] == 8 for r in strata))
        for group in range(4):
            rows = histories[group*8:(group+1)*8]
            self.assertEqual([r['draw_index'] for r in rows], list(range(8)))
            self.assertEqual(rows[1]['status'], 'physical_zero')
            self.assertTrue(rows[2]['physical_unknown']); self.assertTrue(rows[3]['physical_unknown'])
            self.assertFalse(rows[4]['physical_unknown']); self.assertEqual(rows[4]['status'], 'zero_target_outside_onset_prior')

    def test_target_over_proposal_uses_exact_atom_mass_line_and_onset_without_dividing_eight(self):
        histories, _, _ = self.build()
        expected = math.log(2.)-.7+math.log(.5)+math.log(1./60.)
        self.assertAlmostEqual(histories[0]['log_importance_weight_before_draw_average'], expected)
        self.assertAlmostEqual(histories[0]['log_importance_weight'], expected)
        self.assertEqual(histories[0]['q_atom_mass'], .25)
        expected_escape = math.log(4.)-.7+math.log(.5)+math.log(1./60.)
        self.assertAlmostEqual(histories[8]['log_importance_weight_before_draw_average'], expected_escape)
        expected_bound = math.log(5.)-.7+math.log(.5)+math.log(1./60.)
        self.assertAlmostEqual(histories[2]['log_unknown_importance_upper_bound_before_draw_average'], expected_bound)
        self.assertIsNone(histories[2]['log_importance_weight_before_draw_average'])
        self.assertIsNone(histories[3]['log_unknown_importance_upper_bound_before_draw_average'])

    def test_native_uses_actual_two_deposits_and_flight_delay_with_no_second_onset(self):
        histories, _, _ = self.build(); row = histories[0]
        self.assertTrue(row['native_requestable'])
        group = prepare.bridge.injection_group(row, row['ordinal'])
        self.assertEqual([s['energy_keV'] for s in group['steps']], row['deposited_energies_keV'])
        self.assertEqual(group['steps'][0]['time_ns'], 0.)
        self.assertAlmostEqual(group['steps'][1]['time_ns'], math.sqrt(3.)/prepare.bridge.C_MM_PER_NS)
        self.assertIsNone(group['sobol_row_index'])
        self.assertNotIn(row['onset_ns'], [s['time_ns'] for s in group['steps']])
        self.assertEqual(histories[6]['deposited_energies_keV'][0], 0.)
        self.assertFalse(histories[6]['native_requestable'])
        self.assertIsNotNone(histories[6]['log_importance_weight_before_draw_average'])

    def test_missing_atom_support_is_explicit_unknown_without_invented_energy_or_dropped_draws(self):
        context = context_fixture()
        context['density'].conditional_atoms = lambda *args, **kwargs: {
            'status': 'unknown_empirical_support', 'atoms': [], 'conditional_mass': None, 'angular_density_per_sr': None}
        histories, strata, _ = self.build(context)
        self.assertEqual(len(histories), 32); self.assertTrue(all(r['proposal_count'] == 8 for r in strata))
        self.assertTrue(all(r['physical_unknown'] for r in histories if r['draw_index'] != 4))
        self.assertTrue(all(r['deposited_energies_keV'] is None and r['logq_atom'] is None and not r['native_requestable']
                            for r in histories))

    def test_flat_input_bindings_deduplicate_exact_refs_and_reject_conflicting_hashes(self):
        first = {'ref': '.local/a.json', 'sha256': 'a'*64}; second = {'ref': '.local/b.json', 'sha256': 'b'*64}
        self.assertEqual(prepare.flat_bindings({'a': first}, [first, second]), [first, second])
        with self.assertRaisesRegex(prepare.W.ControlError, 'conflicting sealed hashes'):
            prepare.flat_bindings(first, {**first, 'sha256': 'c'*64})

    def test_absent_new_config_keeps_original_mass_path_and_numerical_results(self):
        experiment = experiment_fixture()
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples), \
                patch.object(prepare.measured_atoms, 'build_distribution', side_effect=AssertionError('New proposal enabled implicitly')):
            original = prepare.build_histories(experiment, fit_fixture(), context_fixture())
            experiment['proposal']['atom_proposal'] = 'Original empirical conditional masses; no atom removal or energy retuning'
            unchanged = prepare.build_histories(experiment, fit_fixture(), context_fixture())
        self.assertEqual(original, unchanged)
        self.assertEqual(original[0][0]['atom'], prepare.proposal.select_physical_atom(
            FakeDensity().conditional_atoms({}, 1173.228, 0.), .1))
        self.assertAlmostEqual(original[0][0]['log_importance_weight'], math.log(2.)-.7+math.log(.5)+math.log(1./60.))

    def test_explicit_atom_mixture_keeps_physical_target_and_recomputes_known_and_unknown_ratios(self):
        experiment = experiment_fixture()
        experiment['proposal']['atom_proposal_config'] = {'kind': prepare.measured_atoms.KIND, 'physical_mass_fraction': .1}
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples):
            histories, strata, _ = prepare.build_histories(experiment, fit_fixture(), context_fixture())
        self.assertEqual(len(histories), 32); self.assertTrue(all(s['proposal_count'] == 8 for s in strata))
        first = histories[0]; original_mass = first['atom']['conditional_atom_mass']
        self.assertNotAlmostEqual(first['q_atom_mass'], original_mass)
        expected = math.log(2.*original_mass)-.7-first['logq_atom']+math.log(.5)+math.log(1./60.)
        self.assertAlmostEqual(first['log_importance_weight'], expected)
        self.assertEqual(first['physical_branch_density']['density_per_emitted_photon'], 2.*original_mass)
        self.assertEqual(first['atom']['atom_proposal_rule'], prepare.measured_atoms.KIND)
        unknown = histories[2]
        expected_upper = math.log(5.*unknown['atom']['conditional_atom_mass'])-.7-unknown['logq_atom']+math.log(.5)+math.log(1./60.)
        self.assertAlmostEqual(unknown['log_unknown_importance_upper_bound_before_draw_average'], expected_upper)
        self.assertTrue(unknown['physical_unknown'])
        self.assertFalse(histories[4]['native_requestable'])
        self.assertIn('helper', first['atom']['atom_proposal_bindings'])

    def test_unrecognized_atom_config_cannot_silently_fall_back_to_original_mass(self):
        experiment = experiment_fixture(); experiment['proposal']['atom_proposal_config'] = {'kind': 'typo', 'physical_mass_fraction': .1}
        with self.assertRaisesRegex(prepare.W.ControlError, 'Explicitly declare'):
            prepare.build_histories(experiment, fit_fixture(), context_fixture())

    def test_equal_component_allocation_keeps_original_weights_and_all_zero_unknown_identities(self):
        original, _, _ = self.build()
        experiment = experiment_fixture(); experiment['proposal']['component_counts'] = [4, 4]
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples):
            histories, strata, _ = prepare.build_histories(experiment, fit_fixture(), context_fixture())
        self.assertEqual([r['history_id'] for r in histories], [r['history_id'] for r in original])
        self.assertEqual([r['status'] for r in histories], [r['status'] for r in original])
        for stratum in strata:
            self.assertEqual(stratum['sampling_design'], 'fixed_component_counts')
            self.assertEqual(stratum['component_counts'], [4, 4])
            self.assertEqual(stratum['component_masses'], [.5, .5])
            self.assertEqual(stratum['declared_samples'], 8); self.assertEqual(stratum['proposal_count'], 8)
        for before, after in zip(original, histories, strict=True):
            self.assertEqual(after['log_importance_weight'], before['log_importance_weight'])
            self.assertEqual(after['log_unknown_importance_upper_bound_before_draw_average'],
                             before['log_unknown_importance_upper_bound_before_draw_average'])
            self.assertEqual(after['logq_continuous'], before['logq_continuous'])
            self.assertEqual(after['q_atom_mass'], before['q_atom_mass'])
            self.assertEqual(after['allocation_importance_factor'], 1.)

    def test_unequal_component_allocation_multiplies_known_and_unknown_ratios_exactly_once(self):
        experiment = experiment_fixture(); experiment['proposal']['component_counts'] = [2, 6]
        experiment['proposal']['atom_proposal_config'] = {'kind': prepare.measured_atoms.KIND, 'physical_mass_fraction': .1}
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples):
            histories, strata, _ = prepare.build_histories(experiment, fit_fixture(), context_fixture())
            del experiment['proposal']['component_counts']
            original, _, _ = prepare.build_histories(experiment, fit_fixture(), context_fixture())
        self.assertEqual(len(histories), 32)
        self.assertEqual(len({r['history_id'] for r in histories}), 32)
        self.assertTrue(all(r['proposal_count'] == 8 and r['component_counts'] == [2, 6] for r in strata))
        for before, after in zip(original, histories, strict=True):
            factor = 2. if after['draw_index'] < 2 else 2./3.
            self.assertEqual(after['history_id'], before['history_id'])
            self.assertEqual(after['status'], before['status'])
            self.assertEqual(after['physical_branch_density'], before['physical_branch_density'])
            self.assertEqual(after['q_atom_mass'], before['q_atom_mass'])
            self.assertEqual(after['logq_continuous'], before['logq_continuous'])
            self.assertEqual(after['allocation_importance_factor'], factor)
            for key in ('log_importance_weight_before_draw_average', 'log_importance_weight',
                        'log_unknown_importance_upper_bound_before_draw_average'):
                if before[key] is None:
                    self.assertIsNone(after[key])
                else:
                    self.assertAlmostEqual(after[key], before[key]+math.log(factor))
        self.assertEqual(histories[1]['status'], 'physical_zero')
        self.assertTrue(histories[2]['physical_unknown'])
        self.assertIsNotNone(histories[2]['log_unknown_importance_upper_bound_before_draw_average'])
        self.assertEqual(histories[4]['status'], 'zero_target_outside_onset_prior')
        self.assertEqual([r['component_draw_index'] for r in histories[:8]], [0, 1]+list(range(6)))


class SavedDirectionWiringTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=prepare.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.experiment = experiment_fixture()
        self.experiment['proposal']['component_counts'] = [4, 4]
        self.experiment['proposal']['continuous_proposal_config'] = {
            'kind': 'atom_aware_cartesian8_mixture_v1', 'base_mass_fraction': .1}
        evidence = self.root/'saved-evidence.json'; prepare.W.write(evidence, {'kind': 'fixed_test_evidence'})
        self.evidence = evidence; self.component_path = self.root/'component.json'
        base = prepare.proposal.proposal_model(fit_fixture(), 'escape', df=5., scale_multiplier=1., permutation_masses=[.5, .5])
        model = self.atom_model(base, {}, 1332.492, self.experiment['source_mm'], base_mass_fraction=.1)
        self.component = {'kind': 'gegi_saved_direction_student_t_component_v1', 'original_trigger_id': 4,
            'source_mm': self.experiment['source_mm'], 'incident_keV': 1332.492, 'branch': 'escape',
            'stratum_id': 'line-1:escape', 'site_permutation': [0, 1], 'df': 5., 'rho': .5,
            'latent_order': model['latent_order'], 'mean': model['components'][0]['mean'],
            'student_t_scale_matrix': model['components'][0]['student_t_scale_matrix'],
            'base_proposal_sha256': prepare.proposal.storage.sha(prepare.proposal.storage.encoded(model)),
            'input_bindings': [prepare.proposal.binding(evidence)]}

    @staticmethod
    def atom_model(base, kernel, line, source, *, base_mass_fraction):
        model = copy.deepcopy(base)
        model['atom_aware_continuous'] = {'incident_keV': line, 'source_mm': list(source)}
        return model

    def install(self, **changes):
        declaration = {**self.component, **changes}
        prepare.W.write(self.component_path, declaration)
        self.experiment['proposal']['continuous_proposal_config']['saved_direction_component'] = prepare.proposal.binding(self.component_path)
        return declaration

    def test_readonly_loader_accepts_bound_evidence_and_leaves_absent_option_unchanged(self):
        self.assertIsNone(prepare.load_saved_direction_component(self.experiment))
        expected = self.install(); before = copy.deepcopy(self.experiment)
        self.assertEqual(prepare.load_saved_direction_component(self.experiment), expected)
        self.assertEqual(self.experiment, before)

    def test_wrong_identity_source_line_branch_stratum_order_and_missing_evidence_are_rejected(self):
        cases = [{'original_trigger_id': 30}, {'source_mm': [-120., 0., 0.]}, {'incident_keV': 661.657},
                 {'branch': 'absorption'}, {'stratum_id': 'line-0:escape'}, {'site_permutation': [0, 0]},
                 {'input_bindings': []}]
        for changes in cases:
            with self.subTest(changes=changes):
                self.install(**changes)
                with self.assertRaises(prepare.W.ControlError):
                    prepare.load_saved_direction_component(self.experiment)

    def test_component_and_evidence_hash_changes_are_rejected(self):
        self.install()
        self.experiment['proposal']['continuous_proposal_config']['saved_direction_component']['sha256'] = '0'*64
        with self.assertRaises(prepare.W.ControlError):
            prepare.load_saved_direction_component(self.experiment)
        self.install(); self.evidence.write_bytes(b'changed')
        with self.assertRaises(prepare.W.ControlError):
            prepare.load_saved_direction_component(self.experiment)

    def test_one_matching_stratum_uses_component_and_atom_guidance_keeps_original_base_models(self):
        import gegi_atom_aware_continuous_proposal as atom_continuous
        declaration = self.install()
        self.experiment['proposal']['atom_proposal_config'] = {'kind': prepare.measured_atoms.KIND, 'physical_mass_fraction': .1}
        def add(model, declared):
            self.assertEqual(prepare.proposal.storage.sha(prepare.proposal.storage.encoded(model)), declared['base_proposal_sha256'])
            result = copy.deepcopy(model); result['saved_direction_component'] = copy.deepcopy(declared)
            return result
        with patch.object(atom_continuous, 'build_model', side_effect=self.atom_model), \
                patch.object(atom_continuous, 'add_saved_direction_component', side_effect=add) as applied, \
                patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples), \
                patch.object(prepare, 'evaluate_sample', wraps=prepare.evaluate_sample) as evaluated:
            histories, strata, models = prepare.build_histories(self.experiment, fit_fixture(), context_fixture())
        applied.assert_called_once()
        self.assertEqual([key for key, model in models.items() if 'saved_direction_component' in model], ['line-1:escape'])
        self.assertEqual(models['line-1:escape']['saved_direction_component'], declaration)
        self.assertEqual(len(histories), 32)
        self.assertTrue(all(row['proposal_count'] == 8 and row['component_counts'] == [4, 4] for row in strata))
        self.assertTrue(all('saved_direction_component' not in call.kwargs['continuous_model']
                            and 'atom_aware_continuous' not in call.kwargs['continuous_model'] for call in evaluated.call_args_list))

    def test_base_model_rejection_happens_before_any_sampling(self):
        import gegi_atom_aware_continuous_proposal as atom_continuous
        self.install(base_proposal_sha256='0'*64)
        with patch.object(atom_continuous, 'build_model', side_effect=self.atom_model), \
                patch.object(atom_continuous, 'add_saved_direction_component', side_effect=ValueError('base-model hash mismatch')), \
                patch.object(prepare.proposal, 'sample_stratum') as sampler:
            with self.assertRaisesRegex(ValueError, 'base-model hash mismatch'):
                prepare.build_histories(self.experiment, fit_fixture(), context_fixture())
        sampler.assert_not_called()


class PlanPreparationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=prepare.W.ROOT/'.local')
        self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.experiment = experiment_fixture(); self.experiment_path = self.root/'experiment.json'
        prepare.W.write(self.experiment_path, self.experiment)
        self.output = self.root/'prefix'; self.fit = fit_fixture()
        ready = self.root/'native-ready.json'; prepare.W.write(ready, {'channels': [{'id': i} for i in range(1, 35)]})
        native_plan = self.root/'native-plan.json'; prepare.W.write(native_plan, {'native_response_identity': {'kind': 'synthetic'}})
        run = self.root/'RUN_COMPLETE.json'; prepare.W.write(run, {'artifacts': {'native-ready.json': prepare.W.sha(ready)}})
        adc = self.root/'adc.npz'; np.savez(adc, **{'4': np.zeros((34, 29), dtype=np.int16)})
        document = self.root/'candidate-observation.json'; prepare.W.write(document, {'original_trigger_id': 4})
        self.fit.update(bindings={'native_plan': prepare.proposal.binding(native_plan), 'native_run': prepare.proposal.binding(run)},
            source_adc_identity={'file_binding': prepare.proposal.binding(adc),
                                 'input_binding': {'candidate_observation': prepare.proposal.binding(document)}})
        self.observation = {'document': prepare.proposal.binding(document), 'codes_file': prepare.proposal.binding(adc),
            'original_trigger_id': 4, 'observation_index': '4', 'source_adc_identity': self.fit['source_adc_identity'],
            'bindings': {'plan': prepare.proposal.binding(native_plan), 'original_trigger_id': 4,
                         'card_flags': ['unresolved_strip_multiplicity'], 'readout_flags': ['unresolved_strip_multiplicity']}}

    def test_prepare_writes_only_plan_preserving_ambiguity_bindings_and_all_denominators(self):
        before = prepare.W.sha(self.experiment_path)
        with patch.object(prepare.proposal, 'load_fit', return_value=self.fit), \
                patch.object(prepare, 'load_measured_observation', return_value=(self.observation, np.arange(-80., 481., 20.))), \
                patch.object(prepare, 'load_physical_context', return_value=context_fixture()), \
                patch.object(prepare, 'source_hashes', return_value={'tools/gegi_candidate_latent_prepare.py': prepare.W.sha(prepare.__file__)}), \
                patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples), \
                patch.object(prepare.bridge.native.mixed, 'native_request', side_effect=AssertionError('Native request created')):
            summary = prepare.prepare(self.output, self.experiment_path)
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), ['plan.json'])
        self.assertEqual(summary['histories'], 32); self.assertEqual(summary['strata'], 4)
        self.assertFalse(summary['native_started']); self.assertFalse(summary['adc_started'])
        plan = prepare.W.read(self.output/'plan.json')
        self.assertEqual(plan['observation']['bindings']['card_flags'], ['unresolved_strip_multiplicity'])
        self.assertEqual(plan['codesref'], self.observation['codes_file'])
        self.assertEqual(plan['onset_support_ns'], [-40., 20.])
        self.assertEqual(plan['source_choice'], self.experiment['source_choice'])
        self.assertEqual(len(plan['native_channels']), 34)
        self.assertTrue(all(set(item) == {'ref', 'sha256'} for item in plan['input_bindings']))
        self.assertEqual(prepare.W.sha(self.experiment_path), before)
        with self.assertRaisesRegex(prepare.W.ControlError, 'Keep existing latent evidence'):
            prepare.prepare(self.output, self.experiment_path)

    def test_changed_onset_prior_is_not_silently_replaced_by_the_old_support(self):
        self.experiment['first_interaction_onset_prior']['bounds_ns'] = [-20., 20.]
        prepare.W.write(self.experiment_path, self.experiment)
        with self.assertRaisesRegex(prepare.W.ControlError, 'predeclared line/branch strata'):
            prepare.checked_experiment(self.experiment_path)

    def test_saved_component_evidence_bindings_are_recorded_in_the_new_plan(self):
        evidence = self.root/'direction-evidence.json'; prepare.W.write(evidence, {'kind': 'fixed_test_evidence'})
        component = {'kind': 'gegi_saved_direction_student_t_component_v1', 'input_bindings': [prepare.proposal.binding(evidence)]}
        component_path = self.root/'component.json'; prepare.W.write(component_path, component)
        self.experiment['proposal']['continuous_proposal_config'] = {'kind': 'atom_aware_cartesian8_mixture_v1',
            'base_mass_fraction': .1, 'saved_direction_component': prepare.proposal.binding(component_path)}
        prepare.W.write(self.experiment_path, self.experiment)
        with patch.object(prepare.proposal, 'sample_stratum', side_effect=fixed_samples):
            histories, strata, models = prepare.build_histories(experiment_fixture(), fit_fixture(), context_fixture())
        models['escape']['saved_direction_component'] = component
        with patch.object(prepare.proposal, 'load_fit', return_value=self.fit), \
                patch.object(prepare, 'load_measured_observation', return_value=(self.observation, np.arange(-80., 481., 20.))), \
                patch.object(prepare, 'load_physical_context', return_value=context_fixture()), \
                patch.object(prepare, 'source_hashes', return_value={}), \
                patch.object(prepare, 'build_histories', return_value=(histories, strata, models)):
            prepare.prepare(self.output, self.experiment_path)
        inputs = prepare.W.read(self.output/'plan.json')['input_bindings']
        self.assertIn(prepare.proposal.binding(component_path), inputs)
        self.assertIn(prepare.proposal.binding(evidence), inputs)

    def test_declared_component_allocation_is_checked_before_preparation(self):
        self.experiment['proposal']['component_counts'] = [2, 6]
        prepare.W.write(self.experiment_path, self.experiment)
        self.assertEqual(prepare.checked_experiment(self.experiment_path)['proposal']['component_counts'], [2, 6])
        for counts in ([0, 8], [4, 3], [True, 7], None):
            self.experiment['proposal']['component_counts'] = counts
            prepare.W.write(self.experiment_path, self.experiment)
            with self.subTest(counts=counts), self.assertRaisesRegex(prepare.W.ControlError, 'positive integer count'):
                prepare.checked_experiment(self.experiment_path)


if __name__ == '__main__': unittest.main()
