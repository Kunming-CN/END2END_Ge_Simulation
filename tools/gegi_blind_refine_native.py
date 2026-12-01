"""Prepare only missing native lattice nodes after a retained coarse-grid failure."""
from __future__ import annotations
import argparse
from itertools import product
import json
from pathlib import Path
import numpy as np

import gegi_blind_native as native
import scenario_workflow as W


def prepare(output, parent, *, fine_lateral=False, prior=()):
    output=Path(output).resolve();parent=Path(parent).resolve()
    parent,base,_=native.checked_plan(parent)
    W.require((parent/'native-complete.json').exists(),'Complete and retain the original native inputs first.')
    W.require(output.is_relative_to(parent) and output!=parent and (not output.exists() or not any(output.iterdir())),
              'Use a new refinement directory below the original control root.')
    prior=[parent,*[Path(p).resolve() for p in prior]];existing=set();bindings=[]
    for source in prior:
        _,plan,_=native.checked_plan(source);complete=W.read(source/'native-complete.json')
        W.require(complete['plan_sha256']==W.sha(source/'plan.json') and all(W.sha(source/ref)==h for ref,h in complete['artifacts'].items()),
                  'Retained parent native inputs changed.')
        existing|={(tuple(p['cell']),tuple(p['coordinates'])) for p in plan['points'] if p['role']=='training'}
        bindings.append({'ref':source.relative_to(W.ROOT).as_posix(),'complete_sha256':W.sha(source/'native-complete.json')})
    fractions=(-.4,-.2,0.,.2,.4) if fine_lateral else native.FRACTIONS
    depths=np.arange(-5.,6.).tolist()
    points=[{'role':'training','cell':list(cell),'coordinates':[x,y,z]} for cell in native.CELLS
            for x,y,z in product(fractions,fractions,depths) if (x,y)!=(0.,0.) and (cell,(x,y,z)) not in existing]
    W.require(points,'No missing native training nodes in the requested lattice.')
    output.mkdir(parents=True,exist_ok=True)
    request=native.mixed.native_request(output,len(points),response_mode='native_signals_only_v1',drift_cap_ns=1000.,corrected_native=True)
    plan={'kind':native.KIND,'points':points,'injection_energy_keV':native.ENERGY_KEV,
          'center_calibration':base['center_calibration'],'native_request_sha256':W.sha(request),
          'source_sha256':{p.name:W.sha(p) for p in (Path(native.__file__),Path(__file__))},
          'retained_native_sources':bindings,'target_axes':{'xy_pitch':list(fractions),'depth_mm':depths},
          'scope':'Additional independent training lattice nodes only; original holdouts, ADCs, seeds and failed fits retained.'}
    native.mixed.candidates.write_new(output/'plan.json',plan)
    return {'additional_native_groups':len(points),'target_axes':plan['target_axes']}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('prepare','collect'))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--parent',type=Path)
    parser.add_argument('--prior',type=Path,action='append',default=[]);parser.add_argument('--fine-lateral',action='store_true')
    args=parser.parse_args()
    result=prepare(args.output,args.parent,fine_lateral=args.fine_lateral,prior=args.prior) if args.stage=='prepare' else native.collect(args.output)
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','artifacts','native_response_identity')}))


if __name__=='__main__':main()
