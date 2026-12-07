"""Initialize canonical GeGI Al/air (and explicitly Ge) in the locked runtime.

No particle is transported. The original Livermore initialization macro and
canonical GDML are copied unchanged except for the rate-export command.
"""

import argparse
import hashlib
import math
import os
from pathlib import Path
import re
import resource
import shlex
import shutil
import subprocess
import sys
import time

import scenario_workflow as W

DEFAULT_ENERGIES_KEV = (661.657,1173.228,1332.492)


def _energies(energies_keV, energies_file):
    W.require(energies_keV is None or energies_file is None,'Declare explicit energies or an energy file, not both.')
    source = None
    if energies_file is not None:
        path = Path(energies_file).resolve();body = path.read_bytes()
        values = body.decode('utf-8-sig').split()
        source = {'name':path.name,'sha256':hashlib.sha256(body).hexdigest()}
    else:values = DEFAULT_ENERGIES_KEV if energies_keV is None else energies_keV
    W.require(not isinstance(values,(str,bytes)), 'Supply a list of positive finite keV energies.')
    original = list(values)
    W.require(original and not any(type(value) is bool for value in original),'Declare a nonempty numerical energy list.')
    result = [float(value) for value in original]
    W.require(all(math.isfinite(value) and value>0. for value in result) and len(set(result))==len(result),
              'Every requested keV energy must be positive, finite and unique; no duplicate is silently removed.')
    return result, source


def run(geometry, macro, output, energies_keV=None, *, energies_file=None, include_ge=False):
    geometry, macro, output = (Path(path).resolve() for path in (geometry,macro,output))
    W.require(not output.exists(),'Use a fresh passive coefficient output directory')
    W.require(type(include_ge) is bool,'Explicitly choose whether this initialization includes Ge.')
    energies, energy_source = _energies(energies_keV,energies_file)
    prefix = Path(sys.prefix).resolve()
    compiler = shutil.which(os.environ.get('CXX','c++'))
    W.require(compiler is not None and Path(compiler).resolve().is_relative_to(prefix),
              'Use the existing locked transport compiler')
    source = W.ROOT/'transport/gegi_passive_rates.cc'
    reference_bytes = macro.read_bytes()
    reference = reference_bytes.decode('utf-8')
    command = '/GeSignal/PhotonRates/Save photon-rates.csv'
    commands = [line.split('#',1)[0].strip() for line in reference.splitlines()]
    em_commands = [line for line in commands if line.split()[:1] == ['/RMG/Processes/LowEnergyEMPhysics']]
    W.require(reference.count(command) == 1 and '/run/beamOn' not in reference and
        em_commands == ['/RMG/Processes/LowEnergyEMPhysics Livermore'],
        'Use the accepted initialization-only Livermore macro')
    output.mkdir(parents=True)
    shutil.copyfile(geometry,output/'geometry.gdml')
    (output/'rates.mac').write_bytes(reference_bytes.replace(command.encode('utf-8'),
        b'/GeSignal/PassiveRates/Save passive-rates.csv'))
    (output/'energies-keV.txt').write_text(''.join(repr(value)+'\n' for value in energies))
    flags = {k:shlex.split(subprocess.check_output(['geant4-config',k],text=True)) for k in ('--cflags','--libs')}
    binary = output.resolve()/'gegi-passive-rates'
    material_flags = ['-DGEGI_CHAIN_RATES_INCLUDE_GE=1'] if include_ge else []
    compile_args = [compiler,*flags['--cflags'],'-std=c++17','-O2',*material_flags,'-I'+str(prefix/'include/remage'),str(source),
        '-L'+str(prefix/'lib'),'-Wl,-rpath,'+str(prefix/'lib'),'-lremage',*flags['--libs'],'-o',str(binary)]
    start = time.perf_counter()
    with (output/'build.log').open('x') as log:
        built = subprocess.run(compile_args,stdout=log,stderr=subprocess.STDOUT,check=False)
    compile_seconds = time.perf_counter()-start
    W.require(built.returncode == 0,'Passive coefficient exporter build failed; see build.log')
    execute = [str(binary),'-t','1','--rand-seed','20261120','-o','unused.lh5','-g','geometry.gdml','--','rates.mac']
    start = time.perf_counter()
    with (output/'rates.log').open('x') as log:
        result = subprocess.run(execute,cwd=output,stdout=log,stderr=subprocess.STDOUT,check=False)
    elapsed = time.perf_counter()-start
    text = (output/'rates.log').read_text()
    version = re.findall(r'GEANT4_VERSION=(.+)',text)
    W.require(result.returncode == 0 and len(version) == 1,'Passive rate initialization failed; see rates.log')
    receipt = dict(kind='gegi_initialized_chain_material_rates_v1' if include_ge else 'gegi_initialized_passive_rates_v1',returncode=result.returncode,primaries=0,
        geometry_sha256=W.sha(geometry),asset_sha256=W.sha(W.ROOT/'scenarios/assets/gegi_cryostat_v1.json'),
        original_macro_sha256=W.sha(macro),initialized_macro_sha256=W.sha(output/'rates.mac'),
        source_sha256=W.sha(source),binary_sha256=W.sha(binary),geant4_version=version[0],
        physics='Verified Livermore EM command; other settings are identified by the exact initialized_macro_sha256.',
        compile_command=compile_args,command=execute,compile_seconds=compile_seconds,initialization_seconds=elapsed,
        child_peak_rss_bytes=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss*(1 if sys.platform == 'darwin' else 1024),
        table=dict(name='passive-rates.csv',sha256=W.sha(output/'passive-rates.csv')),
        energies_keV=energies,
        include_ge=include_ge,materials=['G4_Al','G4_AIR',*(['G4_Ge'] if include_ge else [])],
        energy_file=dict(name='energies-keV.txt',sha256=W.sha(output/'energies-keV.txt')),
        original_energy_file=energy_source,
        units=dict(energy='keV',density='g/cm3',macroscopic_coefficients='mm^-1'),
        sources=['https://geant4.web.cern.ch/documentation/pipelines/master/prm_html/PhysicsReferenceManual/generalities/particletransport/occurence.html',
            'https://github.com/Geant4/geant4/blob/v11.3.2/source/processes/electromagnetic/utils/src/G4EmCalculator.cc'])
    (output/'passive-rates.json').write_bytes(W.encoded(receipt)+b'\n')
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('geometry','macro','output'):
        p.add_argument('--'+name,type=Path,required=True)
    energy = p.add_mutually_exclusive_group()
    energy.add_argument('--energies-keV',dest='energies_keV',type=float,nargs='+',
                        help='Explicit positive finite unique energies in keV; default is the original three incident lines')
    energy.add_argument('--energies-file',type=Path,
                        help='UTF-8 whitespace-separated positive finite unique energies in keV')
    p.add_argument('--include-ge',action='store_true',help='Explicitly export Ge as well as Al/air in this same zero-primary initialization')
    args = p.parse_args()
    result = run(args.geometry,args.macro,args.output,args.energies_keV,energies_file=args.energies_file,include_ge=args.include_ge)
    print(dict(geant4_version=result['geant4_version'],primaries=result['primaries'],
        compile_seconds=result['compile_seconds'],initialization_seconds=result['initialization_seconds']),flush=True)
