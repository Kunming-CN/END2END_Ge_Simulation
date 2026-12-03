"""Score-only nominal local covariance containment after frozen blind fitting.

These are conditional diagnostics of an uncalibrated local Gaussian, not a
calibration procedure or independent-binomial coverage claim.
"""
from __future__ import annotations
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

import numpy as np
from scipy.stats import chi2

import gegi_blind_position as B


def containment(error, covariance):
    error=np.asarray(error,dtype=float);matrix=np.asarray(covariance,dtype=float)
    if (matrix.shape!=(len(error),len(error)) or not np.isfinite(matrix).all() or
            not np.allclose(matrix,matrix.T,rtol=1e-8,atol=1e-12) or np.linalg.eigvalsh(matrix)[0]<=0):
        return {'status':'unavailable_nonpositive_covariance','dimension':len(error)}
    squared=float(error@np.linalg.solve(matrix,error));limit=float(chi2.ppf(.95,len(error)))
    return {'status':'scored','dimension':len(error),'squared_mahalanobis':squared,
            'nominal_95_threshold':limit,'inside_nominal_95':squared<=limit}


def score(output, fit_name='frozen-blind-fits'):
    output=Path(output);fits=B.read_gzip(output/(fit_name+'.json.gz'))
    acceptance=B.W.read(output/(fit_name+'-acceptance.json'))
    B.W.require(acceptance['fit_sha256']==B.W.sha(output/(fit_name+'.json.gz')),'Position score and fit identities differ.')
    records=[];by_position=defaultdict(list);compatible=Counter();all_status=Counter()
    for fit,scored in zip(fits['fits'],acceptance['records'],strict=True):
        B.W.require(fit['observation_id']==scored['observation_id'],'Covariance-score observation identities differ.')
        all_status[fit['status']]+=1
        row={'observation_id':fit['observation_id'],'fit_status':fit['status'],'case_class':scored['case_class']}
        if fit['status']!='fitted' or len(fit['alternatives'])!=1:
            row['status']='not_a_qualified_single_mode';records.append(row);continue
        best=fit['alternatives'][0]
        if best['local_covariance_status']!='local_linearized' or best['joint_covariance'] is None:
            row['status']='unavailable_unbounded_or_conditional_covariance';records.append(row);continue
        n=len(best['positions_mm']);position_error=np.asarray(scored['position_error_mm'])
        if position_error.shape!=(n,3):
            row['status']='unavailable_truth_matching';records.append(row);continue
        position_cov=np.asarray(best['position_covariance_mm2']);joint_cov=np.asarray(best['joint_covariance'])
        joint_error=np.r_[np.c_[position_error,scored['energy_error_keV']].ravel(),scored['onset_error_ns']]
        row.update(status='scored',position_joint=containment(position_error.ravel(),position_cov),
                   xyz_energy_onset_joint=containment(joint_error,joint_cov),site_marginals=[])
        for i,eid in enumerate(scored['native_event_ids']):
            local=containment(position_error[i],position_cov[i*3:i*3+3,i*3:i*3+3])
            row['site_marginals'].append({'native_event_id':eid,**local});by_position[eid].append(local)
        compatible[row['case_class']]+=1;records.append(row)
    qualified=[r for r in records if r['status']=='scored']
    summary={'kind':'gegi_blind_local_covariance_score_v1','total_observations':len(records),
        'fit_status_counts':dict(all_status),'qualified_single_mode_covariance_observations':len(qualified),
        'qualified_by_case_class':dict(compatible),
        'joint_position_inside_nominal_95':sum(r['position_joint'].get('inside_nominal_95',False) for r in qualified),
        'joint_xyz_energy_onset_inside_nominal_95':sum(r['xyz_energy_onset_joint'].get('inside_nominal_95',False) for r in qualified),
        'conditional_site_marginals':sum(len(rows) for rows in by_position.values()),
        'site_marginals_inside_nominal_95':sum(r.get('inside_nominal_95',False) for rows in by_position.values() for r in rows),
        'by_independent_native_position':[{'native_event_id':eid,'conditional_covariance_observations':len(rows),
            'inside_nominal_95':sum(r.get('inside_nominal_95',False) for r in rows)} for eid,rows in sorted(by_position.items())],
        'records':records,'fit_sha256':B.W.sha(output/(fit_name+'.json.gz')),
        'scope':f"Truth scores completed blind fits only. Gaussian containment uses the retained conditional local covariance with 3N position or (4N+1) joint dimensions. Repeated noise/phase/site combinations share {acceptance['independent_native_positions']} physical positions; counts are conditional diagnostics, not independent-binomial confidence or experimental coverage. Unknown and multimodal cases remain outside a single-Gaussian claim."}
    B.W.write(output/(fit_name+'-uncertainty-score.json'),summary)
    return {k:v for k,v in summary.items() if k not in ('records','by_independent_native_position')}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--fit-name',default='frozen-blind-fits');args=parser.parse_args()
    print(json.dumps(score(args.output,args.fit_name),allow_nan=False))


if __name__=='__main__':main()
