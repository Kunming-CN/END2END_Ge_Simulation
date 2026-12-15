"""Separate the spatial and timing constraint from the three active deposit energies.

This is an analog fit on saved sites, not a likelihood, new photon history or
source estimator. The physical comparison always retains its original energy.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import scipy
from scipy.optimize import lsq_linear

import gegi_incident_phase as phase
import gegi_full_context_proposal as projection
import gegi_photon_chain_fit as fit

W = phase.W
shared = phase.shared
basis = phase.basis
digital = basis.digital
KIND = 'gegi_measured_incident_site_fit_v1'
SCOPE = ('One nonnegative energy per active site shared by 34 contacts. Two independent residual '
         'pole coefficients per contact. Gaussian voltage metric with censored rails. '
         'The free fit relaxes physical energy and angular constraints only at the saved positions '
         'and times. No physical event assignment, exact ADC probability, selection, independent '
         'history, source ranking or new drift. RMS is per original code, not a reduced chi-square.')


class Window:
    def __init__(self,codes,times):
        self.times = times
        self.shape = codes.shape
        self.size = codes.size
        minimum,maximum = codes==digital._ADC_MIN,codes==digital._ADC_MAX
        sign = maximum.astype(float)-minimum.astype(float)
        self.rails = np.flatnonzero(sign)
        # At a rail the unobserved analog voltage lies anywhere beyond the
        # inner half-bin boundary. Nonnegative slack extends that boundary.
        target = (codes-.5*sign)*digital._LSB_V
        self.y = self.project(target)
        self.slack = np.empty((self.size,0))
        if len(self.rails):
            columns = np.zeros((self.size,len(self.rails)))
            columns[self.rails,np.arange(len(self.rails))] = -sign.ravel()[self.rails]
            self.slack = self.project(columns.reshape(*codes.shape,-1)*fit.SIGMA_V)

    def project(self,values):
        y = projection.project_two(values,self.times)/fit.SIGMA_V
        return y.reshape(self.size,-1) if y.ndim==3 else y.ravel()

    def solve(self,design,fixed,upper=None):
        """Profile the residual poles first, then solve free energies and rail slack jointly."""
        count = design.shape[1]
        matrix = np.column_stack([design,self.slack]) if len(self.rails) else design
        target = self.y-fixed
        if matrix.shape[1]:
            high = np.full(matrix.shape[1],np.inf)
            if upper is not None:
                high[0] = upper
            result = lsq_linear(matrix,target,bounds=(0.,high),method='bvls')
            if not result.success or not np.all(np.isfinite(result.x)):
                return dict(status='unavailable_constrained_fit',reason=result.message,rms=None,energies_keV=None)
            residual,energies = result.fun,result.x[:count].tolist()
        else:
            residual,energies = -target,[]
        W.require(np.isfinite(residual).all(),'A nonfinite projected residual is unavailable.')
        return dict(status='finite_voltage_metric',rms=float(np.linalg.norm(residual)/math.sqrt(self.size)),
                    energies_keV=energies)


def _design(reader,index,slot,offsets,first,window,trigger):
    times = trigger+window.times
    values = np.zeros((*window.shape,3))
    for j,(site,offset) in enumerate(zip(slot['sites'],offsets,strict=True)):
        W.require(site['site_index']==j,'Retain every active vertex in physical order.')
        pulse,_ = reader._site_pulse(site['basis_node_index'],index,j,site['position_mm'])
        onset = first+offset
        use = times>=onset
        values[:,use,j] = basis.pulse._sample_pulse(pulse,times[use]-onset)/500.
    A = window.project(values)
    W.require(np.isfinite(A).all(),'Require the actual finite signed response of each site.')
    return A


def _comparison(window,A,energies,ev,nodes):
    # Vary only the final recoil on its continuous Compton support. The
    # photoelectric alternative is discrete and has no energy coordinate.
    end = energies[-1]
    edge = end-end/(1.+2.*end/ev['canonical_electron_rest_keV'])
    fixed = A[:,:2]@energies[:2]
    free_last = window.solve(A[:,2:],fixed,edge)
    declared = []
    for node in nodes:
        recoil = node['terminal_recoil_keV']
        W.require((node['branch']=='absorption' and recoil==end) or
                  (node['branch']=='escape' and 0.<=recoil<=edge),
                  'Retain each exact original terminal energy in its own support.')
        metric = window.solve(A[:,:0],fixed+A[:,2]*recoil)
        declared.append(dict(branch=node['branch'],deposit_keV=recoil,rms=metric['rms'],status=metric['status']))
    return dict(continuous_escape=free_last,escape_recoil_upper_keV=edge,declared=declared)


def _best(values):
    return min((v for v in values if v is not None),default=None)


def run(declaration,output):
    read = phase.measured.studies._reader(W.ROOT)
    _,cfg = read(declaration)
    _,result = read(cfg['phase_result'])
    _,scores = read(result['scores'])
    _,columns = read(scores['columns'])
    _,site = read(columns['site_basis'])
    _,original = read(result['original'])
    _,plan,_ = phase.incident._inputs(result['prepared'],read)
    W.require(cfg['kind']==KIND+'_declaration' and result['kind']==phase.KIND
              and scores['prepared']==columns['prepared']==original['prepared']==result['prepared']
              and result['selected_original_trigger_ids']==plan['configuration']['selected_original_trigger_ids']
              and result['summary'].get('position_guidance')==plan.get('position_guidance'),
              'Use one measured phase result, its exact incident histories and original ID group.')
    contexts = phase.measured._observations(plan)
    windows = {tid:Window(np.asarray(meta['adc_codes']),times) for tid,(_,meta,times) in contexts.items()}
    fits,matrices,lookup,comparisons = [],[],{},[]
    with phase.measured.IncidentReader(W.ROOT,columns['site_basis'],site['native_response_identity'],
                                       site['native_channels']) as reader:
        reader._load_basis()
        for i,(row,prior,slot) in enumerate(zip(result['rows'],original['rows'],site['slots'],strict=True)):
            term = slot['term']
            tid = row['original_trigger_id']
            obs = contexts[tid][0]
            window = windows[tid]
            W.require(tid==term['original_trigger_id']==prior['original_trigger_id'] and row['index']==term['index']==i
                      and obs['native_response_identity']==reader.native_identity and obs['native_channels']==reader.channels,
                      'Match each original path and readout calibration.')
            record = dict(index=i,original_trigger_id=tid,original_status=row['status'],comparisons=[])
            comparisons.append(record)
            if 'terminal' not in row:
                continue
            _,factor = read(row['terminal'])
            bind = factor['bindings']
            _,source = read(bind['source'])
            _,physical = read(source['physical'])
            branch = shared.read(W.ROOT,term['prepared'])
            history = branch['history']
            offsets = history['clock']['interaction_offsets_ns']
            sites = slot['sites']
            W.require(bind['plan']==result['plan'] and bind['index']==i and bind['source']==prior['terminal']
                      and physical['bindings']==source['bindings'] and source['bindings']['prepared']==term['prepared']
                      and len(sites)==len(offsets)==3 and [s['position_mm'] for s in sites]==branch['active_vertices_mm']
                      and bind['period_ns']==float(window.times[1]-window.times[0]),
                      'Do not mix energy constraints across clocks, sources or sites.')
            energies = np.array([v['deposited_energy_keV'] for v in history['ledger']['vertices'] if v['role']=='active'])
            record['absorption_energies_keV'] = energies.tolist()
            for shift in bind['offsets']:
                first = term['first_active_absolute_ns']+shift*bind['period_ns']
                positions = tuple(s['basis_node_index'] for s in sites)
                key = tid,positions,tuple(offsets),first
                if key not in lookup:
                    n = lookup[key] = len(fits)
                    A = _design(reader,i,slot,offsets,first,window,obs['trigger_time_ns'])
                    matrices.append(A)
                    fit_result = window.solve(A,0.)
                    fits.append(dict(fit_index=n,original_trigger_id=tid,basis_nodes=list(positions),
                        positions_mm=branch['active_vertices_mm'],first_active_absolute_ns=first,
                        offsets_ns=offsets,rank=int(np.linalg.matrix_rank(A)),design_sha256=basis._array_sha(A),
                        **fit_result))
                n = lookup[key]
                comparison = _comparison(window,matrices[n],energies,branch['evaluation'],physical['nodes'])
                record['comparisons'].append(dict(offset_periods=shift,fit_index=n,**comparison))
    events = []
    for tid,window in windows.items():
        group = [g for g in fits if g['original_trigger_id']==tid]
        rows = [r for entry in comparisons if entry['original_trigger_id']==tid for r in entry['comparisons']]
        events.append(dict(original_trigger_id=tid,full_shape=list(window.shape),rail_codes=len(window.rails),
            site_clock_fits=len(group),rank_deficient=sum(g['rank']<3 for g in group),
            unavailable_fits=sum(g['rms'] is None for g in group),ordered_comparisons=len(rows),
            unavailable_comparisons=sum(r['continuous_escape']['rms'] is None or
                                        any(d['rms'] is None for d in r['declared']) for r in rows),
            minimum_free_rms=_best(g['rms'] for g in group),
            minimum_declared_rms=_best(d['rms'] for r in rows for d in r['declared']),
            minimum_continuous_escape_rms=_best(r['continuous_escape']['rms'] for r in rows)))
    summary = dict(status='saved_site_voltage_metric_only',events=events,distinct_fits=len(fits),
        sigma_V=fit.SIGMA_V,new_native=0,new_adc_scores=0,new_draws=0,new_selector_calls=0)
    if 'position_guidance' in plan:
        summary['position_guidance'] = plan['position_guidance']
    modules = (phase,phase.measured,basis,digital,projection,fit)
    hashes = {Path(m.__file__).name:W.sha(m.__file__) for m in modules}
    hashes[Path(__file__).name] = W.sha(__file__)
    shared.save(output,dict(kind=KIND,declaration=declaration,phase_result=cfg['phase_result'],
        site_basis=columns['site_basis'],source_sha256=hashes,numpy_version=np.__version__,scipy_version=scipy.__version__,
        fits=fits,terms=comparisons,summary=summary,scope=SCOPE))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    path,out = args.declaration.resolve(),args.output.resolve()
    W.require(path.is_relative_to(W.ROOT) and out.is_relative_to(W.ROOT/'.local') and not out.exists(),
              'Supply a project declaration and a new local output file.')
    print(json.dumps(run(shared.binding(W.ROOT,path),out),allow_nan=False))


if __name__=='__main__':
    main()
