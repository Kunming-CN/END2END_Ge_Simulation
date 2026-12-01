"""Exact-Cs census recovery and development/holdout separation checks."""

import csv
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import gegi_compton_energy_kernel as energy
import gegi_empirical_compton_joint as joint
import gegi_exact_cs_kernel as exact


class ExactCsKernelTests(unittest.TestCase):
    def test_single_line_source_fixes_final_census_without_changing_historical_source(self):
        original = Path(exact.__file__).with_name('gegi_native_compton_sampler.cc').read_text()
        historical = exact.derived_source(original, historical_count_check=True)
        corrected = exact.derived_source(original)
        self.assertIn('count!=33000', historical)
        self.assertEqual(corrected, historical.replace('count!=33000', 'count!=11000'))
        self.assertIn('std::array<double,1> energies = {661.657}', corrected)
        self.assertIn('eindex<1', corrected)

    def test_holdout_never_changes_fitted_atoms_or_angular_mass(self):
        mass = 510.99891
        samples = [[(5*b+i, -1+(b+.5)/8,
                     energy.free_outgoing(exact.INCIDENT_KEV,-1+(b+.5)/8,mass), False)
                    for b in range(16) for i in range(5)] for _ in range(2)]
        changed = [[(i,c,e if i%5 else .95*e,bad) for i,c,e,bad in group] for group in samples]
        first = exact.build_kernel(samples, dict(native_electron_rest_keV=mass))
        second = exact.build_kernel(changed, dict(native_electron_rest_keV=mass))
        self.assertEqual(first['development_counts'], [64,64])
        self.assertEqual(first['heldout_counts'], [16,16])
        for name in ('livermore_bins','free_klein_nishina_control_bins'):
            bins = first['incident_groups'][0][name]
            self.assertEqual(math.fsum(b['development_angular_mass'] for b in bins),1.)
            training = {i for b in bins for i in b['development_sample_indices']}
            heldout = {i for b in bins for i in b['heldout_sample_indices']}
            self.assertFalse(training & heldout)
            self.assertEqual(training | heldout,set(range(80)))
            for a,b in zip(bins,second['incident_groups'][0][name],strict=True):
                self.assertEqual(a['development_angular_mass'],b['development_angular_mass'])
                self.assertEqual(a.get('development_residual_atoms'),b.get('development_residual_atoms'))
        model = joint.angular_model(first,exact.INCIDENT_KEV)
        self.assertAlmostEqual(model['cumulative'][-1],1.)
        for c in np.linspace(-1,1,17):
            nodes = joint.joint_nodes(first,exact.INCIDENT_KEV,float(c),model)
            self.assertAlmostEqual(math.fsum(nodes['weights']),1.)
        self.assertEqual(energy.conditional_nodes(first,662.,0.)['status'],'incident_energy_unrepresented')

    def test_recovery_requires_complete_identified_physical_samples(self):
        fields = ('model_id','sample_index','E0_keV','energy_index','seed','status',
                  'cos_true','Eout_keV','cos_free_native_mass','closure_keV')
        rows = [dict(zip(fields,(m,i,exact.INCIDENT_KEV,0,exact.SEEDS[m],'sampled',0.,300.,0.,0.)))
                for m,count in enumerate((2,1)) for i in range(count)]
        with tempfile.TemporaryDirectory() as folder, patch.object(exact,'COUNTS',(2,1)):
            file = Path(folder)/'samples.csv'
            def save(values):
                with file.open('w',newline='') as stream:
                    writer = csv.DictWriter(stream,fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(values)
            save(rows)
            self.assertEqual([len(s) for s in exact.checked_samples(file)[0]],[2,1])
            for invalid in (rows[:-1], rows+[rows[0]],
                            [dict(rows[0],E0_keV=662.),*rows[1:]],
                            [dict(rows[0],closure_keV=.01),*rows[1:]],
                            [*rows[:-1],dict(rows[-1],cos_free_native_mass=.01)]):
                save(invalid)
                with self.assertRaises(ValueError):
                    exact.checked_samples(file)


if __name__ == '__main__':
    unittest.main()
