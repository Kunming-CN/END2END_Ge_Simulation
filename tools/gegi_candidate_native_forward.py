"""Bind a saved candidate to the existing direct-native local prefix.

Preparation uses the existing saved-ADC/calibration admission in the locked
SciPy environment. Execution reuses the Windows NumPy prefix unchanged.
No transport truth is read, and the initial candidate status is preserved.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np

import gegi_native_forward_refinement as forward

W=forward.W
KIND='gegi_saved_candidate_native_forward_v1'


def admitted_start(initial,observed,volts):
    """A complete incompatible single mode can test a forward-model discrepancy."""
    W.require(initial['kind']=='gegi_saved_candidate_blind_position_fit_v1' and
              initial['status'] in ('fitted','unknown_model_incompatible') and
              initial['fit']['status']==initial['status'] and len(initial['fit']['alternatives'])==1,
              'Use a complete single-mode measured fit; preserve missing history and multimodal cases.')
    W.require(observed['status']=='measured' and observed['adc_window_status']=='captured' and
              forward.storage.encoded(observed)==forward.storage.encoded(initial['observation']),
              'The complete original ADC observation must match the sealed initial fit.')
    best=initial['fit']['alternatives'][0]
    W.require(best['optimizer_success'] is True and len(best['cells'])==2 and
              len(best['positions_mm'])==len(best['energies_keV'])==2,
              'Use a completed two-site blind starting point.')
    volts=np.asarray(volts)
    W.require(volts.shape==(34,len(forward.SAMPLE_NS)) and np.isfinite(volts).all() and
              observed['all_contact_ids']==list(forward.digital.CONTACT_IDS) and
              observed['sample_time_from_trigger_ns']==forward.SAMPLE_NS.tolist(),
              'Saved ADC channel/time layout differs from the native prefix.')
    codes=np.rint(volts/forward.digital._LSB_V).astype('<i4')
    W.require(np.array_equal(volts,codes*forward.digital._LSB_V) and
              np.all(codes>=forward.digital._ADC_MIN) and np.all(codes<=forward.digital._ADC_MAX),
              'Preserve exact original signed ADC codes; analog or resampled inputs are not accepted.')
    W.require(forward.storage.sha(np.asarray(volts,dtype='<f8',order='C'))==observed['adc_window_volts_sha256'],
              'Original all34 ADC voltage bytes changed.')
    return best,codes


def prepare(output,run,initial_fit,center,direct_grid,*,expected_fit_sha256):
    import gegi_candidate_blind_fit as candidate
    import gegi_direct_position_calibration as calibration
    output,run,initial_fit,center,direct_grid=(Path(p).resolve() for p in (output,run,initial_fit,center,direct_grid))
    W.require(output.is_relative_to(W.ROOT/'.local') and output!=W.ROOT/'.local' and
              (not output.exists() or not any(output.iterdir())),'Use a new project-local prefix directory.')
    W.require(W.sha(initial_fit)==expected_fit_sha256,'The predeclared initial candidate fit changed.')
    initial=forward.read_gzip(initial_fit);trigger_id=initial['observation']['original_trigger_id']
    bindings={'acquisition':run/'candidate-acquisition.json','candidate_archive':run/candidate.storage.ARCHIVE_NAME,
              'center_calibration':center,'direct_grid':direct_grid}
    W.require({key:W.sha(path) for key,path in bindings.items()}==initial['input_sha256'],
              'Original acquisition, candidate archive or calibration changed.')
    manifest,_,bank=calibration.load(center,direct_grid)
    observed,volts,provenance=candidate.observation(run,trigger_id,manifest)
    best,codes=admitted_start(initial,observed,volts)
    W.require(bank['native_response_identity']==manifest['native_response_identity']==initial['direct_grid']['native_response_identity'] and
              forward.storage.encoded(provenance)==forward.storage.encoded(initial['provenance']),
              'Saved calibration/native admission or acquisition provenance changed.')
    W.require({key:W.sha(path) for key,path in bindings.items()}==initial['input_sha256'] and
              W.sha(initial_fit)==expected_fit_sha256,'Saved inputs changed while preparing the candidate prefix.')
    cells=best['cells'];parameters=[v for xyz,energy in zip(best['positions_mm'],best['energies_keV'],strict=True) for v in (*xyz,energy)]
    parameters.append(best['onset_relative_to_trigger_ns'])
    geometry={row['id']:row for row in manifest['channels']};pitch=geometry[2]['strip_center_mm']-geometry[1]['strip_center_mm']
    lo=[];hi=[]
    for cell in cells:
        x,y=(geometry[cid]['strip_center_mm'] for cid in cell)
        lo.extend((x-.4*pitch,y-.4*pitch,-5.,.01));hi.extend((x+.4*pitch,y+.4*pitch,5.,3*sum(best['energies_keV'])))
    lo.append(-40.);hi.append(20.)
    W.require(np.all(np.asarray(parameters)>lo) and np.all(np.asarray(parameters)<hi),
              'The blind start is not inside the declared native-prefix support.')
    output.mkdir(parents=True,exist_ok=True)
    with (output/'adc-windows.npz').open('xb') as stream:np.savez_compressed(stream,**{str(trigger_id):codes})
    W.write(output/'candidate-observation.json',observed)
    request=forward.native.mixed.native_request(output,1,response_mode='native_signals_only_v1',
        event_id_policy=forward.native.mixed.STREAMING_EVENT_ID_POLICY,drift_cap_ns=1000.,corrected_native=True)
    files={**bindings,'initial_candidate_fit':initial_fit,'original_native_request':run/'native-request.json',
           'adc-windows.npz':output/'adc-windows.npz','candidate_observation':output/'candidate-observation.json'}
    refs=('gegi_candidate_native_forward.py','gegi_native_forward_refinement.py','gegi_blind_native.py',
          'gegi_native_center_calibration.py','gegi_pulse_stream.py','gegi_digital_readout.py',
          'gegi_candidate_blind_fit.py','gegi_direct_position_calibration.py')
    plan={'kind':forward.KIND,'purpose':KIND,'observation_id':trigger_id,'original_trigger_id':trigger_id,
        'cells':cells,'parameters':parameters,'bounds':[lo,hi],
        'parameter_order':[f'{axis}{i+1}_{unit}' for i in range(2) for axis,unit in
                           (('x','mm'),('y','mm'),('z','mm'),('energy','keV'))]+['onset_ns'],
        'initial_candidate_status':initial['status'],'initial_blind_algorithm_sha256':initial['source_sha256']['gegi_blind_position.py'],
        'sample_time_from_trigger_ns':forward.SAMPLE_NS.tolist(),'native_response_identity':manifest['native_response_identity'],
        'initial_interpolated_weighted_residual_rms':best['weighted_residual_rms'],
        'input_binding':{key:{'ref':path.relative_to(W.ROOT).as_posix(),'sha256':W.sha(path)} for key,path in files.items()},
        'native_request_sha256':W.sha(request),'source_sha256':{ref:W.sha(Path(__file__).with_name(ref)) for ref in refs},
        'position_difference_step_mm':forward.POSITION_STEP_MM,'onset_difference_step_ns':forward.ONSET_STEP_NS,
        'native_injection_energy_keV':forward.native.ENERGY_KEV,
        'candidate_provenance':provenance,'original_archive_adc_sha256':observed['archive_adc_sha256'],
        'original_archive_record_sha256':observed['archive_record_sha256'],
        'original_adc_window_volts_sha256':observed['adc_window_volts_sha256'],
        'scope':'One direct-native local prefix for the original saved candidate. Initial model incompatibility remains explicit. All34 original signed ADC, free XYZ/energy/common onset; no truth, transport, field solve, new grid, noise or gate changes.'}
    forward.native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'original_trigger_id':trigger_id,'initial_candidate_status':initial['status'],'cells':cells,
        'initial_interpolated_weighted_residual_rms':best['weighted_residual_rms'],
        'all34_adc_window_sha256':observed['adc_window_volts_sha256'],'plan_sha256':W.sha(output/'plan.json'),'native_started':False}


def run_prefix(output):
    output,plan,_=forward.checked(output)
    W.require(plan.get('purpose')==KIND,'Select a prepared saved-candidate prefix.')
    result=forward.run_prefix(output)
    receipt={'kind':KIND,'original_trigger_id':plan['original_trigger_id'],
        'initial_candidate_status':plan['initial_candidate_status'],'candidate_status':plan['initial_candidate_status'],
        'native_prefix_status':result['status'],'initial_interpolated_weighted_residual_rms':plan['initial_interpolated_weighted_residual_rms'],
        'initial_native_weighted_residual_rms':result['initial_native_weighted_residual_rms'],
        'native_weighted_residual_rms':result['native_weighted_residual_rms'],
        'parameters':result['parameters'],'parameter_order':plan['parameter_order'],
        'native_groups':result['native_groups'],'elapsed_seconds':result['elapsed_seconds'],
        'completed_prefix_sha256':W.sha(output/'COMPLETE.json'),'plan_sha256':result['plan_sha256'],
        'input_binding':plan['input_binding'],'scope':'One residual-checked local step; initial unknown status retained. No convergence, calibrated interval, source-position or experimental validation claim.'}
    W.write(output/'candidate-forward-receipt.json',receipt)
    return {k:v for k,v in receipt.items() if k!='input_binding'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare-candidate','run-prefix'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--run',type=Path)
    parser.add_argument('--initial-fit',type=Path);parser.add_argument('--center-calibration',type=Path)
    parser.add_argument('--direct-grid',type=Path);parser.add_argument('--expected-fit-sha256');args=parser.parse_args()
    result=prepare(args.output,args.run,args.initial_fit,args.center_calibration,args.direct_grid,expected_fit_sha256=args.expected_fit_sha256) if args.stage=='prepare-candidate' else run_prefix(args.output)
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':main()
