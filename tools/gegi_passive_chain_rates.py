"""Exact saved material rates for explicitly supported photon energies only.

No initialization, interpolation, endpoint replacement or material aliasing is
performed. Passive scatter recoils remain passive losses, never Ge/native
depositions. Ge CSV provenance belongs to the caller's bound physical-context
experiment; these CSVs do not invent a shared initialization/runtime receipt.
"""
from __future__ import annotations

from copy import deepcopy
import csv
import math
from numbers import Real
from pathlib import Path

import scenario_workflow as W

KIND='gegi_exact_saved_passive_chain_material_rates_v1'
PASSIVE_KIND='gegi_initialized_passive_rates_v1'
CHAIN_KIND='gegi_initialized_chain_material_rates_v1'
RATE_FIELDS=('photoelectric','compton','rayleigh','pair')
PASSIVE_MATERIALS=('G4_Al','G4_AIR')
PASSIVE_HEADER=['material','energy_keV','density_g_cm3',*[name+'_per_mm' for name in RATE_FIELDS]]
GE_HEADER=PASSIVE_HEADER[1:]


class ExactMaterialRates:
    """Bind actual saved material initializations and explicitly listed Ge CSVs.

    rate_at returns the existing PhotonRates only for that material's exact
    stored positive finite Float64 energy; absent/unsupported input is None.
    Vacuum needs no rate lookup and also returns None, not an invented zero
    material. The geometry consumer must treat its vacuum segments separately.
    """
    def __init__(self,root,*,geometry_binding,passive_receipts,ge_table_bindings):
        from gegi_photon_continuation import PhotonRates, rates_from_csv, GE_G4_DENSITY_G_CM3
        self.root=Path(root).resolve();W.require(self.root==W.ROOT,'Read rates from this existing project and its exact saved bindings.')
        W.require(type(ge_table_bindings) is list and bool(ge_table_bindings),
                  'Explicitly bind the nonempty Ge table list from the physical-context experiment.')
        W.require(type(passive_receipts) is list and bool(passive_receipts),
                  'Explicitly bind a nonempty list of saved zero-primary material initialization receipts.')
        files={}
        def bound(item):
            W.require(type(item) is dict and set(item)=={'ref','sha256'},'Bind actual rate inputs by exact ref/SHA256.')
            path=W.safe_path(self.root,item['ref'])
            W.require(path.is_file() and W.sha(path)==item['sha256'],'A saved material-rate input is missing or changed: '+item['ref'])
            W.require(item['ref'] not in files or files[item['ref']]==item,'Conflicting material-rate input hashes.')
            files[item['ref']]=deepcopy(item)
            return path
        bound(geometry_binding)
        asset=self.root/'scenarios/assets/gegi_cryostat_v1.json'
        asset_binding={'ref':asset.relative_to(self.root).as_posix(),'sha256':W.sha(asset)};bound(asset_binding)
        asset_doc=W.read(asset)
        W.require(asset_doc['radiation_material']['geant4_material']=='G4_Al' and asset_doc['world']['material']=='G4_AIR',
                  'The canonical passive material names changed; do not reuse another material coefficient.')
        self._rates={name:{} for name in (*PASSIVE_MATERIALS,'G4_Ge')}
        merges={material:0 for material in self._rates}
        def merge(material,energy,value):
            if energy in self._rates[material]:
                W.require(self._rates[material][energy]==value,
                          'Saved material rates disagree at one exact material/energy; do not average, prefer a source or interpolate.')
                merges[material]+=1
            else:self._rates[material][energy]=value
        initializations=[]
        for item in passive_receipts:
            receipt_path=bound(item);receipt=W.read(receipt_path)
            W.require(receipt['kind'] in (PASSIVE_KIND,CHAIN_KIND) and receipt['returncode']==0 and receipt['primaries']==0 and
                      receipt['geometry_sha256']==geometry_binding['sha256'] and receipt['asset_sha256']==asset_binding['sha256'] and
                      receipt['units']=={'energy':'keV','density':'g/cm3','macroscopic_coefficients':'mm^-1'} and
                      type(receipt['geant4_version']) is str and bool(receipt['geant4_version']) and
                      type(receipt['physics']) is str and bool(receipt['physics']),
                      'Use a real zero-primary material initialization receipt with this exact geometry/asset/units and recorded physics version.')
            materials=(*PASSIVE_MATERIALS,'G4_Ge') if receipt['kind']==CHAIN_KIND else PASSIVE_MATERIALS
            if receipt['kind']==CHAIN_KIND:
                W.require(receipt.get('include_ge') is True and 'materials' in receipt and 'energies_keV' in receipt,
                          'The chain material receipt must explicitly declare Ge, all materials and initialized energies.')
            else:W.require(receipt.get('include_ge',False) is False,'A passive-only receipt cannot declare Ge initialization.')
            if 'materials' in receipt:
                W.require(type(receipt['materials']) is list and len(receipt['materials'])==len(materials) and
                          set(receipt['materials'])==set(materials),'The receipt kind and complete material list disagree.')
            table=receipt_path.parent/receipt['table']['name']
            W.require(table.parent==receipt_path.parent and table.suffix=='.csv',
                      'Use the actual adjacent material CSV named by the initialization receipt.')
            table_binding={'ref':table.relative_to(self.root).as_posix(),'sha256':receipt['table']['sha256']};bound(table_binding)
            energy_file_binding=None
            if receipt.get('energy_file') is not None:
                energy_file=receipt_path.parent/receipt['energy_file']['name']
                W.require(energy_file.parent==receipt_path.parent,'Use the adjacent energy file named by the initialization receipt.')
                energy_file_binding={'ref':energy_file.relative_to(self.root).as_posix(),'sha256':receipt['energy_file']['sha256']};bound(energy_file_binding)
            entries={material:{} for material in materials};densities={}
            with table.open(encoding='utf-8-sig',newline='') as stream:
                reader=csv.DictReader(stream)
                W.require(reader.fieldnames==PASSIVE_HEADER,'Keep the exact material CSV keV/g/cm3/inverse-mm schema.')
                for row in reader:
                    material=row['material'];energy=float(row['energy_keV']);density=float(row['density_g_cm3'])
                    coefficients=[float(row[name+'_per_mm']) for name in RATE_FIELDS]
                    W.require(material in entries and math.isfinite(energy) and energy>0. and
                              energy not in entries[material] and math.isfinite(density) and density>0. and
                              all(math.isfinite(value) and value>=0. for value in coefficients) and
                              (material not in densities or densities[material]==density),
                              'Retain unique exact material/energy rows, positive consistent densities and finite nonnegative inverse-mm coefficients.')
                    if material=='G4_Ge':
                        W.require(math.isclose(density,GE_G4_DENSITY_G_CM3,rel_tol=1e-14),
                                  'Use the same canonical Ge density validation as rates_from_csv.')
                    total=math.fsum(coefficients)
                    W.require(math.isfinite(total) and total>0.,'The initialized total must be a positive finite sum of all four processes.')
                    entries[material][energy]=PhotonRates(total,coefficients[0],coefficients[1]);densities[material]=density
            energies=set(entries['G4_Al'])
            W.require(energies and all(set(values)==energies for values in entries.values()),
                      'The saved exporter must retain the exact complete material set at every initialized energy.')
            if 'energies_keV' in receipt:
                declared=receipt['energies_keV']
                W.require(type(declared) is list and declared and
                          all(type(value) in (int,float) and math.isfinite(value) and value>0. for value in declared) and
                          len(declared)==len(set(declared)) and set(declared)==energies,
                          'The declared initialized energy list and exact material CSV support disagree.')
            for material,values in entries.items():
                for energy,value in values.items():merge(material,energy,value)
            initializations.append({'receipt':deepcopy(item),'table':table_binding,'energy_file':energy_file_binding,
                'materials':list(materials),'declared_energies_keV':deepcopy(receipt.get('energies_keV')),
                'exact_energies_keV':sorted(energies),'densities_g_cm3':densities,
                'initialization':{key:deepcopy(receipt[key]) for key in
                    ('kind','primaries','returncode','geant4_version','physics','geometry_sha256','asset_sha256',
                     'original_macro_sha256','initialized_macro_sha256','source_sha256','binary_sha256','units')}})
        ge_sources=[]
        for item in ge_table_bindings:
            path=bound(item)
            with path.open(encoding='utf-8-sig',newline='') as stream:
                W.require(csv.DictReader(stream).fieldnames==GE_HEADER,'Use the actual Ge CSV keV/g/cm3/inverse-mm columns.')
            entries=rates_from_csv(path)
            for energy,value in entries.items():merge('G4_Ge',energy,value)
            ge_sources.append({'table':deepcopy(item),'exact_energy_count':len(entries)})
        self.identity={'kind':KIND,'geometry':deepcopy(geometry_binding),'asset':asset_binding,
            'passive_receipts':deepcopy(passive_receipts),'passive_initializations':initializations,
            'ge_table_bindings':deepcopy(ge_table_bindings),'ge_tables':ge_sources,'identical_energy_merges':merges,
            'required_ge_density_g_cm3':GE_G4_DENSITY_G_CM3,
            'ge_density_validation':'Existing rates_from_csv checks every stored Ge density against the canonical reference; raw values remain bound in each CSV.',
            'exact_energies_keV':{material:sorted(values) for material,values in self._rates.items()},
            'total_rule':'math.fsum(photoelectric,compton,rayleigh,pair) in mm^-1; photoelectric and Compton components remain separate.',
            'lookup_rule':'Exact saved material and Float64 energy key only; no interpolation, tolerance match, endpoint clamp or material substitution.',
            'ge_provenance_rule':'The caller authenticates the complete legacy Ge CSV list against its physical-context experiment. Each explicit initialization receipt has its own runtime provenance; no common runtime is inferred across legacy CSVs or mixed receipts.',
            'vacuum_rule':'Vacuum has no interaction coefficient and is skipped by the geometry/density operator; None is not a fabricated zero PhotonRates.',
            'passive_recoil_rule':'Energy lost in Al/AIR is passive recoil; it is never a native Ge deposition.',
            'input_bindings':list(files.values()),'new_initializations':0,'new_primaries':0,
            'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__),
                'tools/gegi_photon_continuation.py':W.sha(Path(__file__).with_name('gegi_photon_continuation.py'))}}

    def rate_at(self,material,energy):
        if not isinstance(material,str) or material not in self._rates or isinstance(energy,bool) or not isinstance(energy,Real) or not math.isfinite(energy) or energy<=0.:
            return None
        return self._rates[material].get(float(energy))
