"""Read gamma-cascade settings from the original bound macro/runtime.

No transport is run. Only the evidenced remage1.1.0/Geant4-11.3.2 build is
admitted. Its remage constructor overrides Geant4's correlated-gamma default.
Unknown versions/control flow remain unsupported, never guessed as disabled.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shlex

import scenario_workflow as W

KIND = 'gegi_cascade_gamma_physics_identity_v1'
KNOWN_RUNTIME = {
    'remage': {'version':'1.1.0','archive_sha256':'a530e97339b28b71458939f74a7a434aaddd5414787042a5f5ed85f09c44638e'},
    'geant4': {'version':'11.3.2','archive_sha256':'f5615f6cab9b30a204be0a96af4596f7c8bdbef830a3b91c86f219842bb9dd9d'}}
SOURCES = {
    'remage_physics': {'url':'https://github.com/legend-exp/remage/blob/v1.1.0/src/RMGPhysics.cc',
        'sha256':'95c4a4e377ce5c913c6d5a16de22f44171e5c8d194be3c562d213547f4094353',
        'git_blob_sha1':'0419b1cca8d8f598888bb833cd4201633367559c'},
    'remage_header': {'url':'https://github.com/legend-exp/remage/blob/v1.1.0/include/RMGPhysics.hh',
        'sha256':'338edf0431b5553433df0e0f5c95fae37c8a4424e61700a0cde95065e0a08c2a',
        'installed_header_matches_upstream':True},
    'geant4_parameters': {'url':'https://github.com/Geant4/geant4/blob/v11.3.2/source/processes/hadronic/models/de_excitation/management/src/G4DeexPrecoParameters.cc',
        'sha256':'87cd80846a5ea3f397ee5e83d84022b05670e7e564aee65d68e6c96728d590fd'},
    'geant4_messenger': {'url':'https://github.com/Geant4/geant4/blob/v11.3.2/source/processes/hadronic/models/de_excitation/management/src/G4DeexParametersMessenger.cc',
        'sha256':'4230acb81d5983dd6b84a772c13c461e4d3fe56c0829963aa13fa810aa3eac2f'}}
COMMANDS = {'/RMG/Processes/EnableGammaAngularCorrelation':'remage_enable',
    '/RMG/Processes/GammaTwoJMAX':'remage_two_j',
    '/process/had/deex/correlatedGamma':'geant4_enable',
    '/process/had/deex/maxTwoJ':'geant4_two_j'}
SCOPE = ('Identity of the known runtime implementation and effective correlated-gamma/maximum-2J '
    'settings only, derived from original bound inputs. This records enabled model configuration, '
    'not validation of a Co60 angular distribution, complete cascade coefficients, detector data, '
    'source inference or uncertainty coverage. Unknown versions/builds or unresolved macro control '
    'flow are unsupported. No original macro, runtime or saved scientific result is rewritten.')


def _bound(root,binding):
    W.require(type(binding) is dict and set(binding)=={'ref','sha256'},'Bind the original cascade input by ref/SHA256.')
    path=W.safe_path(root,binding['ref'])
    W.require(path.is_file() and W.sha(path)==binding['sha256'],'An original cascade input changed: '+binding['ref'])
    return path


def derive(root,macro_binding,runtime,*,runtime_evidence=None,evidence_bindings=None):
    """Return known settings or explicit unsupported identity without simulation.

    runtime_evidence={document:{ref,sha256},path:['runtime']} binds the exact
    original JSON container/path; streaming contexts use ['checked','runtime'].
    Optional evidence_bindings maps SOURCES keys to cached exact-source bindings.
    Omitting original runtime evidence cannot establish a known identity.
    """
    root=Path(root).resolve();macro=_bound(root,macro_binding);inputs=[deepcopy(macro_binding)]
    reasons=[];runtime_identity={name:{key:runtime.get('packages',{}).get(name,{}).get(key)
        for key in ('version','archive_sha256','build')} for name in KNOWN_RUNTIME}
    if runtime_evidence is None:
        reasons.append('original_runtime_is_not_bound_to_a_recorded_input')
    else:
        document=W.read(_bound(root,runtime_evidence['document']));value=document
        for key in runtime_evidence['path']:value=value[key]
        W.require(value==runtime,'Use the exact original recorded runtime, not the current installed environment.')
        inputs.append(deepcopy(runtime_evidence['document']))
    if not all(all(runtime_identity[name].get(key)==value for key,value in expected.items())
               for name,expected in KNOWN_RUNTIME.items()):
        reasons.append('unsupported_runtime_version_or_unidentified_build')
    for name,item in (evidence_bindings or {}).items():
        W.require(name in SOURCES and W.sha(_bound(root,item))==SOURCES[name]['sha256'],
                  'The pinned cascade implementation evidence changed.')
        inputs.append(deepcopy(item))
    settings={key:{'value':None,'origin':'inferred_unknown','evidence':None}
              for key in ('gamma_angular_correlation','gamma_two_j_max')}
    result={'kind':KIND,'status':'unsupported_unknown_cascade_identity','macro':deepcopy(macro_binding),
        'runtime_identity':runtime_identity,'runtime_payload_sha256':W.digest(runtime),
        'runtime_evidence':deepcopy(runtime_evidence),'settings':settings,'comparison_identity':None,
        'source_evidence':deepcopy(SOURCES),'input_bindings':inputs,'commands':[],
        'unsupported_reasons':reasons,'source_sha256':{'tools/'+Path(__file__).name:W.sha(__file__)},'scope':SCOPE}
    if reasons:return result
    settings['gamma_angular_correlation']={'value':True,'origin':'pinned_default',
        'evidence':'remage1.1.0 RMGPhysics constructor enables correlation when G4VERSION_NUMBER>=1130, overriding Geant4 default false.'}
    settings['gamma_two_j_max']={'value':10,'origin':'pinned_default',
        'evidence':'Geant4-11.3.2 G4DeexPrecoParameters::Initialise sets fTwoJMAX=10; the remage constructor leaves it unchanged.'}
    initialized=False;initializations=0
    for number,line in enumerate(macro.read_text(encoding='utf-8-sig').splitlines(),1):
        try:tokens=shlex.split(line,comments=True,posix=True)
        except ValueError:
            reasons.append('unresolved_macro_quoting_at_line_'+str(number));continue
        if not tokens:continue
        command,args=tokens[0],tokens[1:]
        if command in ('/control/execute','/control/loop','/control/foreach','/control/shell','/control/alias') or line.rstrip().endswith('\\'):
            reasons.append('unresolved_macro_control_flow_at_line_'+str(number))
        if command=='/run/initialize':
            initialized=True;initializations+=1
            if initializations>1:reasons.append('multiple_physics_initialization_epochs')
        if command.startswith('/run/reinitialize'):
            reasons.append('unresolved_physics_reinitialization_at_line_'+str(number))
        if command not in COMMANDS:continue
        row={'line':number,'command':command,'arguments':args,'state':'after_initialize' if initialized else 'PreInit'}
        result['commands'].append(row)
        if initialized:
            row['status']='unsupported_outside_PreInit';reasons.append('cascade_command_outside_PreInit_at_line_'+str(number));continue
        kind=COMMANDS[command]
        try:
            if len(args)>1 or args and any(character in args[0] for character in '{}'):
                raise ValueError('unresolved command argument')
            if kind.endswith('enable'):
                token=args[0].lower() if args else ('true' if kind=='remage_enable' else 'false')
                if token not in ('true','false','1','0'):raise ValueError('unsupported boolean spelling')
                value=token in ('true','1')
                settings['gamma_angular_correlation']={'value':value,'origin':'explicit','evidence':deepcopy(row)}
            else:
                if not args and kind=='remage_two_j':raise ValueError('required positive integer')
                value=int(args[0]) if args else 10
                if value<0 or kind=='remage_two_j' and value==0:raise ValueError('unsupported spin limit')
                settings['gamma_two_j_max']={'value':value,'origin':'explicit','evidence':deepcopy(row)}
                if kind=='remage_two_j':
                    settings['gamma_angular_correlation']={'value':True,'origin':'explicit','evidence':deepcopy(row),
                        'side_effect':'RMGPhysics::SetGammaTwoJMAX also calls SetCorrelatedGamma(true).'}
            row['status']='applied_in_PreInit'
        except ValueError as error:
            row.update(status='unsupported_argument',reason=str(error));reasons.append('unresolved_cascade_argument_at_line_'+str(number))
    if not initialized:reasons.append('missing_explicit_physics_initialization')
    if reasons:
        for setting in settings.values():setting.update(value=None,origin='inferred_unknown')
    else:
        result['status']='known'
        result['comparison_identity']={'kind':KIND,'remage_version':'1.1.0','geant4_version':'11.3.2',
            **{key:value['value'] for key,value in settings.items()}}
    return result


def from_library(root,library):
    """Derive legacy/new library identity from its own original macro/runtime."""
    provenance=library['provenance'];source=library['source_contract']['id']
    if source=='ba137m_initial_inventory_v1':
        W.require(library['source_contract'].get('mode')=='initial_daughter_inventory_decay',
                  'Bind the explicitly separate initial-daughter family, not a new Cs parent.')
        evidence={'document':provenance['source_context'],'path':['checked','runtime']}
    else:
        W.require(source in ('cs137_point_decay_v1','co60_point_decay_v1','gegi_mono_gamma_v1'),
                  'A different source exporter must explicitly bind its original runtime container.')
        evidence={'document':provenance['transport_inputs']['prepared.json'],'path':['runtime']}
    return derive(root,provenance['transport_inputs']['run.mac'],provenance['runtime'],runtime_evidence=evidence)


def require_known(identity):
    W.require(identity.get('kind')==KIND and identity.get('status')=='known',
              'Unsupported unknown cascade gamma physics identity: '+', '.join(identity.get('unsupported_reasons',[])))
    return deepcopy(identity['comparison_identity'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--library',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();root=args.root.resolve();library=args.library.resolve();output=args.output.resolve()
    W.require(library.is_relative_to(root) and output.is_relative_to(root/'.local') and not output.exists(),
              'Read the original library and save one new local identity receipt.')
    result=from_library(root,W.read(library));result['library']={'ref':library.relative_to(root).as_posix(),'sha256':W.sha(library)}
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('xb') as target:target.write(W.encoded(result)+b'\n')
    print(json.dumps({'kind':KIND,'status':result['status'],'settings':result['settings'],
        'unsupported_reasons':result['unsupported_reasons']},allow_nan=False))


if __name__=='__main__':main()
