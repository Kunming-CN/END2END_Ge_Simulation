"""Measured-only three-site fit with variable projection on full ADC windows.

Nonlinear coordinates are the three ordered Ge positions (mm) and the
first-active arrival relative to the measured trigger (ns). At each point
eliminate the two homogeneous poles per electrode and solve the three shared
nonnegative energies. No incident line, photon prior or true source is used.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

import gegi_photon_chain_fit as chain
import gegi_full_context_proposal as projection
import gegi_native_forward_refinement as native

W = native.W
KIND = 'gegi_measured_position_onset_fit_v1'
C = chain.forward.embedding.C_MM_PER_NS
ARRAY_KEYS = ('free_vector', 'arrival_ns', 'energies_keV', 'prediction_volts',
              'design', 'residual', 'projected_jacobian', 'energy_jacobian')
SCOPE = ('Fixed measured cell assignment and explicit order. Full unrailed ADC voltage metric only. '
         'Positive site energies are profiled jointly across all electrodes. Zero-energy sites remain '
         'in the clock but their coordinates are held, not measured. Neither a physical photon '
         'likelihood, source estimate, multiplicity inference nor a convergence claim.')


def arrival_clock(point):
    """t_i = t_first + sum_{k<i} |x_{k+1}-x_k|/c, with the complete derivative."""
    xyz = point[:9].reshape(3,3)
    times = np.full(3,point[-1],dtype=float)
    derivative = np.zeros((3,10))
    derivative[:,9] = 1.
    lengths = []
    for j in (1,2):
        length = math.dist(xyz[j],xyz[j-1])
        if not math.isfinite(length) or length<=0.:
            raise ValueError('An internal flight has no defined direction at coincident sites.')
        lengths.append(length)
        times[j] += math.fsum(lengths)/C
        gradient = (xyz[j]-xyz[j-1])/(length*C)
        derivative[j:,3*j-3:3*j] -= gradient
        derivative[j:,3*j:3*j+3] += gradient
    return times,derivative


def _energies(A,y):
    """The complete three-variable nonnegative least squares problem has eight faces."""
    best = np.zeros(3)
    residual = -y
    cost = float(residual@residual)
    for mask in range(1,8):
        sites = [j for j in range(3) if mask & (1<<j)]
        values,_,rank,_ = np.linalg.lstsq(A[:,sites],y,rcond=None)
        # Every feasible optimum has an independent representation. Singular
        # designs remain flagged and cannot supply unique fitted coordinates.
        if rank!=len(sites) or np.any(values<=0.):
            continue
        r = A[:,sites]@values-y
        if r@r < cost:
            best[:] = 0.
            best[sites] = values
            residual,cost = r,float(r@r)
    dual = A.T@residual
    error = np.finfo(float).eps*max(A.shape)*np.linalg.norm(A,axis=0)*(
        np.linalg.norm(y)+np.linalg.norm(A)*np.linalg.norm(best))
    positive = best>0.
    valid = np.all(np.abs(dual[positive])<=error[positive]) and np.all(dual[~positive]>=-error[~positive])
    status = 'regular_energy_face'
    rank = int(np.linalg.matrix_rank(A))
    if not valid:
        status = 'unresolved_energy_optimum'
    elif rank<3:
        status = 'rank_deficient_energy_design'
    elif not positive.any():
        status = 'no_active_energy'
    elif np.any(dual[~positive]<=error[~positive]):
        status = 'unknown_derivative_at_energy_transition'
    return best,residual,dict(status=status,rank=rank,dual=dual.tolist(),roundoff=error.tolist(),
        positive_sites=np.flatnonzero(positive).tolist(),held_sites=np.flatnonzero(~positive).tolist())


def profile(point,cells,times,y,response):
    arrivals,_ = arrival_clock(point)
    shape = (34,len(times))
    columns = np.stack([chain.forward._response(response,x,cell,t,shape) for x,cell,t in
                        zip(point[:9].reshape(3,3),cells,arrivals,strict=True)],axis=2)
    design = projection.project_two(columns,times).reshape(-1,3)/chain.SIGMA_V
    energy,r,face = _energies(design,y)
    arrays = dict(free_vector=point,arrival_ns=arrivals,energies_keV=energy,prediction_volts=columns@energy,
                  design=design,residual=r,projected_jacobian=None,energy_jacobian=None)
    W.require(all(a is None or np.isfinite(a).all() for a in arrays.values()),
              'A nonfinite site profile cannot supply a residual.')
    return arrays,face


def linearize(arrays,face,cells,times,response,config):
    """Differentiate the active normal equations, including the residual term."""
    W.require(face['status']=='regular_energy_face','A unique differentiable energy face is required.')
    point = arrays['free_vector']
    xyz = point[:9].reshape(3,3)
    arrivals,clock = arrival_clock(point)
    active = face['positive_sites']
    A = arrays['design'][:,active]
    r = arrays['residual']
    fixed = np.zeros((len(r),10))
    coupling = np.empty((len(active),10))
    h,k = config['position_step_mm'],config['onset_step_ns']
    for row,j in enumerate(active):
        def volts(x,t):
            return chain.forward._response(response,x,cells[j],t,(34,len(times)))
        t = arrivals[j]
        local = np.empty((34,len(times),4))
        for axis,step in enumerate(h*np.eye(3)):
            local[:,:,axis] = (volts(xyz[j]+step,t)-volts(xyz[j]-step,t))/(2.*h)
        local[:,:,3] = (volts(xyz[j],t+k)-volts(xyz[j],t-k))/(2.*k)
        local = projection.project_two(local,times).reshape(-1,4)/chain.SIGMA_V
        dA = local[:,3:4]*clock[j]
        dA[:,3*j:3*j+3] += local[:,:3]
        fixed += arrays['energies_keV'][j]*dA
        coupling[row] = r@dA
    # For r=Ae-y, A^T dr=-(dA)^T r. QR avoids squaring the condition
    # number in the solve. Inactive energies remain zero on this face.
    Q,R = np.linalg.qr(A,mode='reduced')
    dE = np.linalg.solve(R,-Q.T@fixed-np.linalg.solve(R.T,coupling))
    J = fixed+A@dE
    W.require(np.isfinite(J).all() and np.isfinite(dE).all(),'Nonfinite profiled derivative.')
    arrays['energy_jacobian'] = np.zeros((3,10))
    arrays['energy_jacobian'][active] = dE
    arrays['projected_jacobian'] = J


def solve_case(plan,plan_binding,observed,times,response,checkpoint,resume):
    decl = plan['configuration']
    config = chain.checked_config(plan['config'])
    cells = [decl['cells'][j] for j in decl['interaction_order']]
    lower,upper = np.asarray(decl['free_bounds'],dtype=float)
    scales = np.asarray(decl['parameter_scales'],dtype=float)
    y = projection.project_two(observed,times).ravel()/chain.SIGMA_V
    arrays = dict.fromkeys(ARRAY_KEYS)
    arrays['free_vector'] = np.asarray(decl['start_free_vector'],dtype=float)
    history,face,failure,gradient = [],None,None,None
    status = 'running'

    def hashes():
        return {k:None if a is None else chain._hash_array(a) for k,a in arrays.items()}

    if resume is not None:
        state,arrays = resume['state'],resume['arrays']
        W.require(state['kind']==KIND and state['plan']==plan_binding and set(arrays)==set(ARRAY_KEYS)
                  and hashes()==state['current_arrays_sha256'] and state['accepted_free_vector']==arrays['free_vector'].tolist(),
                  'A measured fit must resume its exact accepted point, plan and arrays.')
        if state['phase']=='finished':
            return state,arrays
        history,face = deepcopy(state['iterations']),deepcopy(state['energy_face'])

    def emit(phase):
        r = arrays['residual']
        state = dict(kind=KIND,plan=plan_binding,phase=phase,optimization_status=status,iterations=history,
            accepted_free_vector=arrays['free_vector'].tolist(),energy_face=face,native_failure=failure,
            accepted_response_status='unavailable' if r is None else 'available',
            parameter_order=[f'site_{j}_{axis}_mm' for j in range(3) for axis in 'xyz']+['first_active_ns'],
            accepted_energies_keV=None if r is None else arrays['energies_keV'].tolist(),
            native_weighted_residual_rms=None if r is None else float(np.linalg.norm(r)/math.sqrt(len(r))),
            accepted_steps=sum(row['accepted'] for row in history),attempted_steps=len(history),
            current_arrays_sha256=hashes(),linearization_pending=arrays['projected_jacobian'] is None,
            final_gradient=gradient,scope=SCOPE)
        checkpoint(state,arrays)
        return state

    stage = 'initial_profile'
    attempted = arrays['free_vector']
    try:
        if arrays['residual'] is None:
            if plan['rail_codes']:
                status = 'unsupported_censored_profile'
                return emit('finished'),arrays
            if not np.all((attempted>lower)&(attempted<upper)):
                status = 'unsupported_start_outside_open_box'
                return emit('finished'),arrays
            try:
                arrival_clock(attempted)
            except ValueError:
                status = 'unsupported_start_undefined_flight'
                return emit('finished'),arrays
            arrays,face = profile(attempted,cells,times,y,response)
            emit('accepted_profile')
        while True:
            point,r = arrays['free_vector'],arrays['residual']
            attempted = point
            if face['status']!='regular_energy_face':
                status = face['status']
                break
            if len(history)>=config['max_steps']:
                status = 'stopped_max_steps_unresolved'
                break
            if history and history[-1]['relative_decrease']<=config['relative_chi2_tol'] and history[-1]['step_l2']<=config['scaled_step_tol']:
                status = 'stopped_small_step_unresolved'
                break
            if arrays['projected_jacobian'] is None:
                stage = 'accepted_derivative'
                linearize(arrays,face,cells,times,response,config)
                emit('accepted_linearization')
            free = [3*j+a for j in face['positive_sites'] for a in range(3)]+[9]
            J = arrays['projected_jacobian'][:,free]
            scaled = J*scales[free]
            g = scaled.T@r
            gradient = dict(free_indices=free,rank=int(np.linalg.matrix_rank(scaled)),scaled=g.tolist(),
                            projected=chain.bounded.projected_gradient(point[free],g,lower[free],upper[free],scales[free]))
            if gradient['rank']<len(free):
                status = 'rank_deficient_position_time'
                break
            if gradient['projected']['inf_norm']<=config['scaled_gradient_inf_tol']:
                status = 'stopped_local_face_stationary_unresolved'
                break
            direction = chain.bounded.bounded_step(J,r,point[free],lower[free],upper[free],scales[free],
                max_scaled_norm=config['max_scaled_step_norm'])
            step = dict(accepted=False,before=point.tolist(),gradient=gradient,direction=direction,trials=[])
            history.append(step)
            if direction['status']!='bounded_linear_kkt_satisfied':
                status = 'stopped_bounded_linear_unresolved'
                break
            if direction['scaled_step_l2']<=config['scaled_step_tol']:
                status = 'stopped_small_step_unresolved'
                break
            cost = float(r@r)
            stage = 'trial_profile'
            for fraction in chain.BACKTRACK_FRACTIONS:
                attempted = point.copy()
                attempted[free] += fraction*np.asarray(direction['step'])
                trial = dict(point=attempted.tolist(),fraction=fraction)
                step['trials'].append(trial)
                if not np.all((attempted>lower)&(attempted<upper)):
                    trial['status'] = 'outside_original_box'
                    continue
                try:
                    arrival_clock(attempted)
                except ValueError as error:
                    trial.update(status='undefined_flight',reason=str(error))
                    continue
                proposed,new_face = profile(attempted,cells,times,y,response)
                new_cost = float(proposed['residual']@proposed['residual'])
                trial.update(status=new_face['status'],cost=new_cost,energies_keV=proposed['energies_keV'].tolist())
                if new_face['status']=='unresolved_energy_optimum':
                    status = new_face['status']
                    break
                if new_cost<cost:
                    arrays,face,gradient = proposed,new_face,None
                    step.update(accepted=True,relative_decrease=(cost-new_cost)/max(cost,1.),
                                step_l2=float(np.linalg.norm((attempted-point)/scales)))
                    break
            if not step['accepted']:
                if status=='running':
                    status = 'stopped_no_decrease_unresolved'
                break
            emit('accepted_profile')
    except np.linalg.LinAlgError as error:
        status = 'unknown_linear_algebra'
        failure = dict(stage=stage,point=attempted.tolist(),reason=str(error))
        if stage=='trial_profile':
            history[-1]['trials'][-1]['status'] = status
    except native.NativePointUnavailable as error:
        status = 'unknown_native_response'
        failure = dict(stage=stage,point=attempted.tolist(),record=chain._json(error.record))
        if stage=='trial_profile':
            history[-1]['trials'][-1]['status'] = status
    return emit('finished'),arrays
