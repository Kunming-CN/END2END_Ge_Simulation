"""Correlated two-energy response and physical Ge continuation at fixed sites.

All first-scatter atoms retain their original masses. Integrate the second
recoil on its physical interval with the truncated normal probability
coordinate of gegi_gaussian_escape_quadrature. The angular density, path
density and conditional measurement factors use separate output fields.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from scipy.special import log_ndtr, ndtri_exp, logsumexp

import gegi_candidate_empirical_prepare as candidate
import gegi_gaussian_escape_quadrature as gauss
import gegi_two_cell_recoil as first

W,read,bind=first.W,first.read,first.bind
save=first.rays.shared.cells.fit.save
path_of=first.rays.shared._path
photon=gauss.photon
M=photon.ELECTRON_REST_KEV
KIND='gegi_two_cell_terminal_v1'


class Rates:
    """Vector form of the existing bulk Ge log interpolants, with exact knots."""
    def __init__(self,inputs):
        coefficients,_=candidate.coefficient_inputs([path_of(t) for t in inputs['rate_tables']],
            path_of(inputs['geometry']),path_of(inputs['kernel']),read(inputs['normalization']),path_of(inputs['grid']))
        self.knots=np.array(sorted(coefficients))
        self.x=np.log(self.knots)
        self.values=np.array([[getattr(coefficients[e],name+'_per_mm') for e in self.knots]
                              for name in ('total','photoelectric','compton')])
        W.require(np.all(self.values>0.),'Require positive rates on the original Ge support.')
        self.y=np.log(self.values)

    def at(self,e,i):
        j=np.searchsorted(self.knots,e)
        W.require(np.all(e>=self.knots[0]) and np.all(j<len(self.knots)),'No material rate extrapolation.')
        return np.where(e==self.knots[j],self.values[i,j],np.exp(np.interp(np.log(e),self.x,self.y[i])))


def _normalizer(energy):
    # Integrate k²(k+1/k-1+c²) dc using t=1+x(1-c)=1/k.
    x=energy/M
    t=1.+2.*x
    l=np.log1p(2.*x)
    return (.5*(1.-1./t**2)+l-2.*(l+1./t-1.)/x+(t-2.*l-1./t)/x**2)/x


def _segments(upper,centre,sigma,order):
    u,w=gauss.unit_rule(order)
    for sign in (1.,-1.):
        # Reflect the right side of the centre onto the negative normal tail.
        ends=[-sign*centre/sigma,sign*(upper-centre)/sigma]
        low=np.minimum(*ends)
        high=np.minimum(0.,np.maximum(*ends))
        idx=np.flatnonzero(low<high)
        if not idx.size:
            continue
        a,b=log_ndtr(low[idx]),log_ndtr(high[idx])
        W.require(np.all(a<b),'Physical normal interval lost floating point resolution.')
        mass=b+np.log(-np.expm1(a-b))
        z=ndtri_exp(np.logaddexp(a[:,None],mass[:,None]+np.log(u)))
        recoil=centre[idx,None]+sign*sigma*z
        yield idx,np.clip(recoil,0.,upper[idx,None]),mass[:,None]+np.log(w)


def _geometry(crystal,xyz,count):
    a,b=np.asarray(xyz)
    length=math.dist(a,b)
    axis=(b-a)/length
    perp=np.cross(axis,np.eye(3)[np.argmin(abs(axis))])
    perp/=np.linalg.norm(perp)
    phi=np.arange(count)*math.tau/count
    ring=np.cos(phi[:,None])*perp+np.sin(phi[:,None])*np.cross(axis,perp)
    normals,offsets=crystal
    gap=offsets-normals@b
    W.require(np.min(gap)>=-1.e-9 and np.min(offsets-normals@a)>=-1.e-9,'Both fitted sites must be inside Ge.')
    return length,np.maximum(gap,0.),axis@normals.T,ring@normals.T


def _survival(geometry,cosine,total):
    # Project each azimuthal ray onto all faces of the convex Ge crystal.
    length,gap,along,across=geometry
    mu=cosine.reshape(-1,1,1)
    dot=mu*along+np.sqrt(np.maximum(0.,1.-mu*mu))*across
    d=np.divide(gap,dot,out=np.full_like(dot,np.inf),where=dot>0.).min(axis=2)
    return np.exp(-total.reshape(-1,1)*d).mean(axis=1).reshape(cosine.shape)


def _escape(e,centre,sigma,geometry,rates,order):
    minimum=e/(1.+2.*e/M)
    limit=e-minimum
    log_kn=np.log(M/(e**2*_normalizer(e)))
    raw=np.full(e.shape,-np.inf)
    attenuated=raw.copy()
    covered=(e<=rates.knots[-1]) & (minimum>=rates.knots[0])
    for i,r,logw in _segments(limit,centre,sigma,order):
        en=e[i,None]
        out=np.maximum(minimum[i,None],en-r)
        mu=np.maximum(-1.,1.-M*(1./out-1./en))
        k=out/en
        # k² times m/E_out² reduces to m/E_in².
        lw=logw+log_kn[i,None]+np.log(k+1./k-1.+mu**2)
        raw[i]=np.logaddexp(raw[i],logsumexp(lw,axis=1))
        take=covered[i]
        j=i[take]
        if j.size:
            p=_survival(geometry,mu[take],rates.at(out[take],0))
            attenuated[j]=np.logaddexp(attenuated[j],logsumexp(lw[take]+np.log(p),axis=1))
    return raw,attenuated,covered


def _fold(line,order,geometry,states,masses,rates,energy_order):
    x,y=order['deposits_keV']
    cov=np.asarray(order['energy_covariance_keV2'])
    slope=cov[1,0]/cov[0,0]
    sigma=math.sqrt(cov[1,1]-slope*cov[0,1])
    delta=line-states-x
    centre=y+slope*delta
    logfirst=-.5*(math.log(math.tau*cov[0,0])+delta**2/cov[0,0])
    photo=-.5*((states-centre)/sigma)**2-math.log(math.sqrt(math.tau)*sigma)
    escape,survived,valid=_escape(states,centre,sigma,geometry,rates,energy_order)
    length=geometry[0]
    available=(states>=rates.knots[0]) & (states<=rates.knots[-1])
    path=np.full(states.shape,-np.inf)
    hit=states[available]
    total,pe,compton=[rates.at(hit,i) for i in range(3)]
    W.require(np.all(pe+compton<=total),'Retain competing physical processes.')
    path[available]=-length*total-2.*math.log(length)
    absorption=path.copy()
    continuation=path.copy()
    absorption[available]+=np.log(pe)+photo[available]
    continuation[available]+=np.log(compton)+survived[available]
    # Convert a normalized bivariate energy density back to the relative
    # projected voltage factor on the common original measurement space.
    offset=math.log(math.tau)+.5*float(np.linalg.slogdet(cov)[1])-.5*order['unrestricted_sse']
    result=[]
    for section in (slice(None,-1),slice(-1,None)):
        m=masses[section]
        def log_integral(v):
            score=float(logsumexp((logfirst+v)[section],b=m))
            return score if math.isfinite(score) else None
        a,b=log_integral(absorption),log_integral(continuation)
        missing=float(m[~valid[section]].sum())
        combined=float(np.logaddexp(a,b))+offset if missing==0 and a is not None and b is not None else None
        result.append(dict(absorption_log_per_keV2=log_integral(photo),escape_log_per_keV2=log_integral(escape),
            absorption_known_log_per_mm3_keV2=a,escape_known_log_per_mm3_keV2=b,
            absorption_missing_mass=float(m[~available[section]].sum()),escape_missing_mass=missing,
            voltage_log_offset=offset,combined_voltage_log_per_mm3=combined))
    return result


def _branch(kernel,models,branch,reference,key,mode,geometry,rates,energy_order):
    observed=branch[key]
    if observed['status']!='conditional_energy_only':
        return dict(status=observed['status'])
    line=branch['line_keV']
    cos=observed['cosine']
    nodes=first.joint.joint_nodes(kernel,line,cos,models[line])
    order=next(o for o in mode['orders'] if o['order']==branch['order'])
    W.require([[int(i),float(v)] for i,v in nodes['angular_bin_weights']]==observed['conditional_bin_weights']
              and cos==reference[key]['cosine'] and len(nodes['weights'])==observed['atoms']
              and nodes['angular_density_per_sr']==observed['angular_density_per_sr']
              and math.isclose(math.fsum(nodes['weights']),1.,rel_tol=0.,abs_tol=8*np.finfo(float).eps),
              'Keep the complete original conditional atom law and stationary control.')
    e=np.r_[nodes['outgoing_energies_keV'],line-reference[key]['first_keV']]
    emp,free=_fold(line,order,geometry,e,np.r_[nodes['weights'],1.],rates,energy_order)
    emp['angular_density_per_sr']=observed['angular_density_per_sr']
    free['angular_density_per_sr']=photon.solid_angle_density_per_sr(line,cos)
    status='available' if all(v['combined_voltage_log_per_mm3'] is not None for v in (emp,free)) else 'unknown_rate_support'
    return dict(status=status,empirical=emp,stationary=free,atoms=observed['atoms'])


def _points(row,base,kernel,models,crystal,rates,cfg):
    points=[]
    geometry={}
    for p,q in zip(row['points'],base['points'],strict=True):
        branches=[]
        for branch,reference in zip(p['branches'],q['branches'],strict=True):
            ident={k:branch[k] for k in ('mode','order','line_keV')}
            W.require(p['point_index']==q['point_index'] and all(reference[k]==v for k,v in ident.items()),
                      'Keep the same finite and parallel ordered rays.')
            mode=base['modes'][branch['mode']]
            index=branch['mode'],tuple(branch['order'])
            if index not in geometry:
                geometry[index]=_geometry(crystal,[mode['positions_mm'][j] for j in branch['order']],cfg['azimuth_points'])
            branches.append(dict(ident,**{key:_branch(kernel,models,branch,reference,key,mode,geometry[index],rates,cfg['energy_order'])
                                          for key in ('finite','parallel')}))
        points.append(dict(point_index=p['point_index'],branches=branches))
    return points


def run(declaration,folder):
    cfg=read(declaration)
    prior=read(cfg['recoil'])
    settings=read(prior['declaration'])
    predictions=read(settings['predictions'])
    physical=read(cfg['physical_input_profile'])['physical_model']
    inputs=physical['physical_inputs']
    kernel=read(settings['kernel'])
    recipe=read(inputs['normalization'])['recipe']
    W.require(cfg['kind']==KIND+'_declaration' and prior['kind']==first.KIND and inputs['kernel']==settings['kernel']
              and cfg['selected_original_trigger_ids']==prior['selected_original_trigger_ids']
              and recipe['native_first_scatter_electron_rest_keV']==kernel['native_metadata']['native_electron_rest_keV']
              and recipe['canonical_second_scatter_electron_rest_keV']==M and not (folder/'COMPLETE.json').exists(),
              'Use the original first-scatter and canonical second-scatter laws.')
    rates=Rates(inputs)
    crystal=photon.ge_halfspaces_from_gdml(path_of(inputs['geometry']))
    models={e:first.joint.angular_model(kernel,e) for e in physical['incident_lines_keV']}
    folder.mkdir(parents=True,exist_ok=True)
    records=[]
    for record,original in zip(prior['records'],predictions['records'],strict=True):
        tid=record['original_trigger_id']
        file=folder/f'original-{tid}.json'
        if not file.exists():
            row=read(record['result'])
            W.require(row['prediction']==original['result'],'Keep the two-energy covariance at its own location.')
            points=_points(row,read(original['result']),kernel,models,crystal,rates,cfg)
            save(file,dict(declaration=declaration,first=record['result'],original_trigger_id=tid,
                           producer=bind(Path(__file__)),points=points))
        result=W.read(file)
        W.require(result['declaration']==declaration and result['first']==record['result'],'Preserve completed original IDs.')
        rows=[b[k] for p in result['points'] for b in p['branches'] for k in ('finite','parallel')]
        records.append(dict(original_trigger_id=tid,result=bind(file),terms=len(rows),fit_status=record['fit_status'],
            atoms=sum(z.get('atoms',0) for z in rows),known=sum(z['status']=='available' for z in rows),
            zero=sum(z['status']=='zero_angular_mass' for z in rows)))
        print(tid,records[-1]['known'],len(rows),flush=True)
    summary={k:sum(r[k] for r in records) for k in ('terms','atoms','known','zero')}
    summary['unknown']=summary['terms']-summary['known']-summary['zero']
    W.require(summary['atoms']==prior['summary']['atoms'],'Restore every empirical atom once per term.')
    save(folder/'COMPLETE.json',dict(kind=KIND,declaration=declaration,records=records,summary=summary,
        selected_original_trigger_ids=prior['selected_original_trigger_ids'],all_original_trigger_ids=prior['all_original_trigger_ids'],
        archive=prior['archive'],scope=cfg['scope'],producer=bind(Path(__file__)),status='conditional_continuation_only',
        dependencies=[bind(Path(m.__file__)) for m in (first.joint,first.joint.energy,photon,gauss,candidate)],
        source_position_mm=None,source_distance_mm=None,confidence_interval_mm=None))
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    target=args.output.resolve()
    W.require(target.is_relative_to(W.ROOT/'.local'),'Keep the declared results under .local.')
    run(bind(args.declaration),target)
