"""Measured three-site path integration with direct and single passive incidence.

The proposal is numerical. It does not assign probabilities to detector
multiplicity, to measured starts, to interaction orders or to sources.
All six orders of each draw are integrated using their full summed density.
"""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import permutations
import json
import math
from pathlib import Path

import numpy as np

import gegi_passive_terminal_integral as terminal
import gegi_study_artifacts as studies
import scenario_workflow as W

KIND = 'gegi_measured_incident_path_integral_v1'
MODEL = 'fixed_three_active_direct_and_once_scattered_kn'
ORDERS = tuple(permutations(range(3)))
FAMILIES = ('direct', 'G4_Al', 'G4_AIR')
shared = terminal.shared
logsum = terminal._logsum


def _normal_logq(x, means, sigma):
    """Log density of the full uniformly mixed set of saved basins."""
    d = ((means-x)/sigma).reshape(len(means), -1)
    terms = -0.5*np.sum(d*d, axis=1)
    return logsum(terms.tolist())-math.log(len(means))-d.shape[1]*math.log(sigma*math.sqrt(math.tau))


def _profile_component(guides,means,config):
    """Keep unmeasured coordinates at the broad scale, even in the fitted component."""
    law=config.get('measured_component')
    if law is None:
        return None
    indices=[i for i,g in enumerate(guides) if 'profile' in g]
    W.require(indices,'Each event needs an explicit measured guide for this mixture.')
    widths=np.full((len(indices),3,1),config['position_sigma_mm'],dtype=float)
    for k,i in enumerate(indices):
        slots=guides[i]['profile'].get('active_slots',[0,1,2])
        widths[k,slots,0]=law['position_sigma_mm']
    normalizers=3.*np.log(widths[:,:,0]).sum(axis=1)+4.5*math.log(math.tau)
    return indices,means[indices],widths,normalizers,law['mass']


def _active(rng, means, config, component=None):
    """An untruncated position mixture plus a radial component near adjacent sites."""
    sigma, length, alpha = (config[k] for k in ('position_sigma_mm', 'radial_scale_mm', 'radial_fraction'))
    focused=component is not None and rng.random()<component[-1]
    if focused:
        choice=int(rng.integers(len(component[0])))
        index=component[0][choice]
        radial=False
    else:
        index = int(rng.integers(len(means)))
        radial = rng.random() < alpha
    x = means[index].copy()
    if focused:
        x += rng.standard_normal((3,3))*component[2][choice]
    elif radial:
        x[0] += rng.normal(0., sigma, 3)
        for i in (1, 2):
            direction = rng.standard_normal(3)
            norm = math.hypot(*direction)
            if norm == 0.:
                return None
            x[i] = x[i-1]+direction*(rng.exponential(length)/norm)
    else:
        x += rng.normal(0., sigma, (3, 3))
    if not np.isfinite(x).all():
        return None
    logs = []
    for order in ORDERS:
        y = x[list(order)]
        distances = [math.dist(y[i-1], y[i]) for i in (1, 2)]
        if min(distances) <= 0.:
            return None
        guided = math.log1p(-alpha)+_normal_logq(y, means, sigma)
        rays = math.log(alpha)+_normal_logq(y[0], means[:, 0], sigma)
        rays += math.fsum(-r/length-math.log(4.*math.pi*length)-2.*math.log(r) for r in distances)
        broad=logsum([guided,rays])
        if component is not None:
            # Every permutation needs the full mixture density, including
            # components that did not generate this draw.
            _,centres,widths,normalizers,mass=component
            delta=(centres-y)/widths
            terms=-.5*np.sum(delta*delta,axis=(1,2))-normalizers
            fitted=logsum(terms.tolist())-math.log(len(centres))
            broad=logsum([math.log1p(-mass)+broad,math.log(mass)+fitted])
        logs.append(broad)
    # E_q sum_perm f(perm X)/sum_perm q(perm X) = integral f(x) dx.
    # This sum already covers the entire ordered coordinate space once.
    result=dict(points_mm=x.tolist(), guide_index=index, radial=bool(radial),
                order_logq_per_mm9=logs, log_order_sum_q_per_mm9=logsum(logs))
    if component is not None:
        result['drawn_from_measured_component']=bool(focused)
    return result


def _aluminium(rng, parts):
    """Uniform volume over the six disjoint canonical annular cylinder interiors."""
    areas = [(part['rmax_mm']**2-part['rmin_mm']**2) for part in parts]
    volumes = [math.pi*area*(part['zmax_mm']-part['zmin_mm']) for area, part in zip(areas, parts)]
    total = math.fsum(volumes)
    j = int(rng.choice(len(parts), p=np.asarray(volumes)/total))
    part = parts[j]
    radius = math.sqrt(part['rmin_mm']**2+areas[j]*rng.random())
    phi = math.tau*rng.random()
    return [radius*math.cos(phi), radius*math.sin(phi), rng.uniform(part['zmin_mm'], part['zmax_mm'])], -math.log(total)


def _air(rng, source, first):
    """A normalized whole-space proposal cancelling both adjacent inverse squares.

    For A=|x-source|², B=|x-first|² and D=|source-first|,
    integral_0^1 [(1-t) A + t B]^-2 dt = 1/(A B).
    Complete the square at source+t(first-source). A 3D Cauchy of scale
    D sqrt(t(1-t)) mixed with Beta(1/2,1/2) therefore has density
    D/(pi^3 A B). Out-of-air samples remain in the original denominator.
    """
    distance = math.dist(source, first)
    t = math.sin(.5*math.pi*rng.random())**2
    noise = rng.standard_normal(4)
    if not 0. < t < 1. or distance == 0. or noise[3] == 0.:
        return None, None
    point = (1.-t)*np.asarray(source)+t*np.asarray(first)
    point += distance*math.sqrt(t*(1.-t))*noise[:3]/abs(noise[3])
    a, b = math.dist(source, point), math.dist(first, point)
    if not np.isfinite(point).all() or min(a, b) <= 0.:
        return None, None
    return point.tolist(), math.log(distance)-3*math.log(math.pi)-2*math.log(a)-2*math.log(b)


def _support(geometry, point, material):
    if any(abs(v) >= geometry.world_half_width_mm for v in point):
        return 'zero_outside_world'
    actual = geometry.material_at(point)
    if actual is None:
        return 'unknown_material_boundary'
    return 'pending_terminal' if actual == material else 'zero_outside_material'


def _path(geometry, source, active, family, rng, onset, trigger, time_reference):
    if active is None:
        return dict(status='unknown_active_proposal')
    point, logq = None, 0.
    if family == 'G4_Al':
        point, logq = _aluminium(rng, geometry.layout['parts'])
    elif family == 'G4_AIR':
        point, logq = _air(rng, source, active[0])
        if point is None:
            return dict(status='unknown_air_proposal')
    states = [_support(geometry, x, 'G4_Ge') for x in active]
    if point is not None:
        states.append(_support(geometry, point, family))
    status = next((v for v in states if v.startswith('zero_')),
                  next((v for v in states if v.startswith('unknown_')), 'pending_terminal'))
    from gegi_physical_history_native import C_MM_PER_NS
    legs = [math.dist(source, active[0])] if point is None else [math.dist(source, point), math.dist(point, active[0])]
    if min(legs) == 0. and status == 'pending_terminal':
        status = 'unknown_coincident_incidence'
    flight = math.fsum(legs)/C_MM_PER_NS
    initial = onset if time_reference == 'first_active' else onset+flight
    emitted = onset-flight if time_reference == 'first_active' else onset
    return dict(status=status, passive_mm=point, active_vertices_mm=active, support=states,
                log_passive_q_per_mm3=logq if point is not None else None,
                source_to_first_active_flight_ns=flight, emission_from_trigger_ns=emitted,
                first_active_from_trigger_ns=initial, first_active_absolute_ns=trigger+initial)


def _events(spec, read):
    _, complete = read(spec['initialization'])
    ids = spec['selected_original_trigger_ids']
    W.require(complete['kind'] == studies.PHOTON_CHAIN_INITIALIZATION and
              complete['status'] == 'completed_center_initialization_only' and
              ids == complete['selected_original_trigger_ids'] == [a['original_trigger_id'] for a in spec['anchors']]
              and len(ids) == len(set(ids)) > 0 and 3 in complete['site_counts'],
              'Keep the original group and all saved measured three-site starts.')
    plan, result, events = studies._chain_initialization(W.ROOT, complete, read)
    archive = result['candidate_archive']
    W.require(plan['candidate_archive'] == archive and [v['original_trigger_id'] for v in events] == ids,
              'Bind the same ordered original ADC group to the measured initialization.')
    calibration = plan['center_calibration_identity']
    rosters, guidance = studies.incident_guides(W.ROOT, spec, read, plan, events)
    resolved = []
    for ev, anchor in zip(events, spec['anchors'], strict=True):
        obs, _, times, files = terminal.observation(anchor)
        saved = ev['observation']['full_context_identity']
        W.require(archive == obs['archive'] and
                  (obs['original_archive_adc_sha256'], obs['original_archive_record_sha256']) ==
                  (saved['archive_adc_sha256'], saved['archive_record_sha256']) and
                  obs['trigger_time_ns'] == saved['trigger_time_ns'] and obs['full_shape'] == saved['full_shape'] and
                  terminal.response._array_sha(times) == saved['sample_times_from_trigger_ns_sha256'] and
                  terminal.response._array_sha(times+obs['trigger_time_ns']) == saved['absolute_sample_times_ns_sha256'] and
                  calibration['channels'] == obs['native_channels'] and
                  calibration['native_response_identity'] == obs['native_response_identity'],
                  'The original ADC codes, record, sample clock and native calibration must agree.')
        group, = [g for g in ev['groups'] if g['summary']['site_count'] == 3]
        resolved.append(dict(original_trigger_id=ev['original_trigger_id'], anchor=anchor, archive=archive,
                   observation_inputs=list(files.values()), trigger_time_ns=obs['trigger_time_ns'],
                   anchor_index=obs['anchor_index'], pre_indices=obs['pre_indices'], full_shape=obs['full_shape'],
                   sample_times_from_reference_ns=times.tolist(), archive_adc_sha256=saved['archive_adc_sha256'],
                   archive_record_sha256=saved['archive_record_sha256'], center_group=group['result'],
                   unknown_hypotheses=group['summary']['unknown_hypothesis_count'], guides=rosters[ev['original_trigger_id']]))
    return resolved, guidance


def _validate(spec):
    config = spec['proposal']
    mass = spec['line_masses']
    lines = spec['incident_lines_keV']
    sources = spec['source_points']
    lo, hi = spec['uniform_time_from_trigger_ns']
    positive = lambda x: type(x) in (float, int) and math.isfinite(x) and x > 0
    W.require(spec['kind'] == KIND+'_declaration' and spec['source_model'] == MODEL and
              spec['site_count'] == 3 and spec['families'] == list(FAMILIES) and
              spec['time_reference'] in ('source_emission', 'first_active') and
              all(terminal.response._finite(x) for x in (lo, hi)) and lo < hi and
              len(lines) == len(set(lines)) == len(mass) > 0 and all(positive(v) for v in lines+mass) and
              math.isclose(math.fsum(mass), 1., abs_tol=1e-14, rel_tol=0.) and
              len(sources) == len({r['id'] for r in sources}) > 0 and
              all(type(r['id']) is str and r['id'] and len(r['source_mm']) == 3 and
                  all(terminal.response._finite(v) for v in r['source_mm']) for r in sources) and
              type(config['count_per_event']) is int and config['count_per_event'] > 0 and
              type(config['seed']) is int and 0 <= config['seed'] < 2**64 and
              all(positive(config[k]) for k in ('position_sigma_mm','radial_scale_mm','radial_fraction')) and
              config['radial_fraction'] < 1.,
              'Explicitly declare the sources, normalized photon masses, time law and full-support spatial proposal.')
    if 'measured_component' in config:
        law=config['measured_component']
        W.require(set(law)=={'mass','position_sigma_mm'} and positive(law['mass']) and law['mass']<1.
                  and positive(law['position_sigma_mm']) and {r['original_trigger_id'] for r in
                      spec.get('measured_position_guides',[])}==set(spec['selected_original_trigger_ids']),
                  'Declare a measured mixture mass in (0,1), its scale in mm and measured guides for all selected triggers.')


def _draw(event, spec, geometry, index):
    config = spec['proposal']
    W.require(all(g['positions_mm'] is not None for g in event['guides']),
              'Do not sample a partial mixture or replace a missing profile with its center.')
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(
        config['seed'], spawn_key=(event['original_trigger_id'], index))))
    means = np.asarray([g['positions_mm'] for g in event['guides']], dtype=float)
    W.require(means.shape == (len(means), 3, 3) and np.isfinite(means).all(), 'Keep all measured three-site positions.')
    proposal = _active(rng, means, config, _profile_component(event['guides'],means,config))
    time = rng.uniform(*spec['uniform_time_from_trigger_ns'])
    paths = []
    for source in spec['source_points']:
        for order in ORDERS:
            active = None if proposal is None else [proposal['points_mm'][j] for j in order]
            for family in FAMILIES:
                path = _path(geometry, source['source_mm'], active, family, rng, time,
                             event['trigger_time_ns'], spec['time_reference'])
                correction = None if proposal is None or 'passive_mm' not in path else (
                    -proposal['log_order_sum_q_per_mm9']-(path['log_passive_q_per_mm3'] or 0.))
                path.update(source_id=source['id'], source_mm=source['source_mm'], order=list(order), family=family,
                            log_inverse_spatial_proposal=correction)
                paths.append(path)
    return dict(original_trigger_id=event['original_trigger_id'], sample_index=index, proposal=proposal,
                sampled_time_from_trigger_ns=time, paths=paths)


def prepare(declaration, output):
    from gegi_passive_chain_geometry import CanonicalMaterialPaths
    root = W.ROOT
    read = studies._reader(root)
    _, spec = read(declaration)
    _validate(spec)
    for key in ('initialization', 'physical_context_experiment'):
        W.require(set(spec[key]) == {'ref','sha256'} and spec[key]['sha256'], 'Bind original inputs by reference and SHA256.')
    sources = {name: W.sha(root/'tools'/name) for name in (
        'gegi_incident_path_integral.py', 'gegi_passive_terminal_integral.py', 'gegi_study_artifacts.py',
        'gegi_passive_chain_geometry.py', 'gegi_physical_history_native.py')}
    plan_path = output/'plan.json'
    complete = output/'prepared.json'
    if complete.exists():
        saved = W.read(complete)
        W.require(shared.read(root, saved['plan'])['declaration'] == declaration,
                  'Preserve a different completed incident-path preparation.')
        if 'measured_position_guides' in spec:
            _inputs(shared.binding(root,complete),read)
        return saved['summary']
    W.require(plan_path.exists() or not output.exists() or not any(output.iterdir()),
              'Choose a fresh output folder or resume the same declared plan.')
    _, experiment = read(spec['physical_context_experiment'])
    geometry = CanonicalMaterialPaths(root, experiment['physical_inputs']['geometry'])
    W.require(all(geometry.source_admissible(s['source_mm']) for s in spec['source_points']),
              'Every declared source must be inside the canonical external source domain.')
    resuming = plan_path.exists()
    if not resuming:
        events, guidance = _events(spec, read)
        if guidance is not None and guidance['unavailable_count']:
            summary = dict(status='unavailable_measured_guidance',original_ids=spec['selected_original_trigger_ids'],
                guide_counts=[len(e['guides']) for e in events],position_guidance=guidance,active_draws=0,
                source_inference_status='not_evaluated',new_transport=0,new_native=0,new_adc=0,new_noise=0)
            shared.save(output/'UNAVAILABLE.json',dict(kind=KIND+'_unavailable',declaration=declaration,
                        events=events,summary=summary,source_sha256=sources))
            return summary
        plan = dict(kind=KIND+'_plan', declaration=declaration, configuration=spec, source_sha256=sources,
                    numpy_version=np.__version__, events=events, geometry_identity=geometry.identity,
                    archive=events[0]['archive'], native_started=False, new_adc=0, new_noise=0)
        if guidance is not None:
            plan['position_guidance'] = guidance
        shared.save(plan_path, plan)
    plan = W.read(plan_path)
    W.require(plan['declaration'] == declaration and plan['configuration'] == spec and
              plan['source_sha256'] == sources and plan['numpy_version'] == np.__version__ and
              plan['geometry_identity'] == geometry.identity, 'Resume the same incidence law and generator.')
    if resuming:
        studies.check_incident_guides(root,spec,plan,read)
    item = shared.binding(root, plan_path)
    packets, counts = [], Counter()
    for event in plan['events']:
        tid = event['original_trigger_id']
        for i in range(spec['proposal']['count_per_event']):
            path = output/'samples'/f'{tid}-{i}.json'
            if not path.exists():
                shared.save(path, dict(plan=item, **_draw(event, spec, geometry, i)))
            row = W.read(path)
            W.require(row['plan'] == item and row['original_trigger_id'] == tid and row['sample_index'] == i,
                      'Preserve the original sample index, group and generator.')
            packets.append(shared.binding(root, path))
            counts.update(p['status'] for p in row['paths'])
    summary = dict(status='prepared_incident_paths', original_ids=spec['selected_original_trigger_ids'],
        guide_counts=[len(ev['guides']) for ev in plan['events']], active_draws=len(packets),
        paths_by_status=dict(counts), total_line_terms=sum(counts.values())*len(spec['incident_lines_keV']),
        pending_line_terms=counts['pending_terminal']*len(spec['incident_lines_keV']),
        source_inference_status='not_evaluated', new_transport=0, new_native=0, new_adc=0, new_noise=0)
    if 'position_guidance' in plan:
        summary['position_guidance'] = plan['position_guidance']
    shared.save(complete, dict(kind=KIND+'_prepared', status=summary['status'], plan=item, samples=packets,
        summary=summary, scope='One declared active count. The same ordered coordinates feed both lines. '
        'The time proposal equals the declared uniform law with unit shift Jacobian. All unknowns and zeros remain. '
        'No terminal response, selection score, event classification or source estimate.'))
    return summary


def _inputs(item, read):
    W.require(set(item) == {'ref','sha256'} and item['sha256'], 'Bind the prepared incident paths by reference and SHA256.')
    _, prepared = read(item)
    _, plan = read(prepared['plan'])
    _, spec = read(plan['declaration'])
    _validate(spec)
    count = spec['proposal']['count_per_event']
    W.require(prepared['kind'] == KIND+'_prepared' and plan['kind'] == KIND+'_plan' and
              plan['configuration'] == spec and
              [r['original_trigger_id'] for r in plan['events']] == spec['selected_original_trigger_ids'] and
              len(prepared['samples']) == len(plan['events'])*count,
              'Retain every original trigger and its declared outer denominator.')
    studies.check_incident_guides(W.ROOT,spec,plan,read)
    W.require(prepared['summary'].get('position_guidance')==plan.get('position_guidance'),
              'Retain the original measured guidance receipt with the prepared paths.')
    return prepared, plan, spec


def _terms(prepared, plan, spec, read):
    """The outer observations are complete draws, never lines, families or orders."""
    n = spec['proposal']['count_per_event']
    roster = [(s['id'], s['source_mm'], list(order), family) for s in spec['source_points']
              for order in ORDERS for family in FAMILIES]
    j = 0
    for k, item in enumerate(prepared['samples']):
        event = plan['events'][k//n]
        _, sample = read(item)
        W.require(sample['plan'] == prepared['plan'] and sample['sample_index'] == k%n and
                  sample['original_trigger_id'] == event['original_trigger_id'] and
                  [(p['source_id'], p['source_mm'], p['order'], p['family']) for p in sample['paths']] == roster,
                  'Preserve the complete original source, family and ordered-vertex roster.')
        for i, path in enumerate(sample['paths']):
            for line, mass in zip(spec['incident_lines_keV'], spec['line_masses'], strict=True):
                key = dict(index=j, sample=item, sample_index=k%n, path_index=i, incident_keV=line,
                           original_trigger_id=event['original_trigger_id'], source_id=path['source_id'],
                           family=path['family'], order=path['order'])
                correction = path['log_inverse_spatial_proposal']
                key['log_outer_weight'] = None if correction is None else correction+math.log(mass)-math.log(n)
                yield key, event, path
                j += 1


def _checked_factor(read, item, key, event, path, spec, plan, prepared_item):
    """Join a fixed-path result only at its own clock, same incidence and original ADC window."""
    W.require(set(item) == {'ref','sha256'} and item['sha256'], 'Bind every supplied terminal integral.')
    file, result = read(item)
    if result['kind'] == 'gegi_measured_incident_terminals_v1_factor':
        bindings = result['bindings']
        _, scoring = read(bindings['plan'])
        _, declaration = read(scoring['declaration'])
        _, columns = read(declaration['columns'])
        _, incidence = read(columns['incidence'])
        _, rule = read(columns['declaration'])
        _, physical = read(result['physical'])
        index = key['index']
        source = incidence['terms'][index]
        col = columns['rows'][index]
        W.require(scoring['kind']=='gegi_measured_incident_terminals_v1_score_plan'
                  and declaration['prepared']==columns['prepared']==incidence['prepared']==prepared_item
                  and col['key']==bindings['key']==key and bindings['anchor']==event['anchor']
                  and source['prepared']==bindings['prepared'] and col['columns']==bindings['columns']
                  and source['first_active_absolute_ns']==bindings['first_active_absolute_ns']==path['first_active_absolute_ns']
                  and physical['bindings']==bindings and len(physical['nodes'])==len(result['rows'])==rule['energy_order']+1,
                  'Use each measured terminal factor only with its own proposal, ordered sites and original observation.')
        shared.bound(W.ROOT, bindings['columns'])
        for j,(node,row) in enumerate(zip(physical['nodes'],result['rows'],strict=True)):
            request = row['bindings']
            W.require(request['plan']==bindings['plan'] and request['columns']==bindings['columns']
                      and request['physical']==result['physical'] and request['index']==index and request['node_index']==j
                      and row['branch']==node['branch']==('absorption' if j==0 else 'escape')
                      and row['width_keV']==node['width_keV'] and row['outgoing_keV']==node['outgoing_keV']
                      and row['declared_draws']==declaration['draws_per_node']
                      and request['noise_seed']==declaration['first_noise_seed']+index*len(result['rows'])+j,
                      'Preserve each terminal measure, signal, seed and original noise denominator.')
        return result['summary']
    model = studies.DIRECT_TERMINAL_MODEL if path['family'] == 'direct' else studies.PASSIVE_TERMINAL_MODEL
    config = dict(source_model=model, source_points=spec['source_points'],
                  original_trigger_ids=spec['selected_original_trigger_ids'],
                  acquisition=dict(candidate_archive=plan['archive']))
    W.require(result['kind'] == studies.PASSIVE_TERMINAL_INTEGRAL and
              result['original_trigger_id'] == key['original_trigger_id'] and
              studies._identity(W.ROOT, config, result, file, read) == 'bound',
              'Use the bound terminal integral for the requested original event.')
    _, declaration = read(result['declaration'])
    _, response = read(result['terminal_result'])
    _, incidence = read(response['nodes'][0]['prepared'])
    _, scoring = read(result['plan'])
    observation = scoring['observation']
    W.require(all(declaration[k] == v for k,v in event['anchor'].items()) and
              observation['original_archive_adc_sha256'] == event['archive_adc_sha256'] and
              observation['original_archive_record_sha256'] == event['archive_record_sha256'] and
              response['first_active_absolute_ns'] == path['first_active_absolute_ns'] and
              incidence['history']['clock']['source_to_first_active_flight_ns'] == path['source_to_first_active_flight_ns'] and
              incidence['physical_context_experiment'] == spec['physical_context_experiment'] and
              incidence['incident_keV'] == key['incident_keV'] and
              all(incidence[k] == path[k] for k in ('source_id','source_mm','passive_mm','active_vertices_mm')) and
              (path['family'] == 'direct' or incidence['evaluation']['vertex_materials'][0] == path['family']),
              'A terminal factor cannot be borrowed from another incidence, source, energy, order, clock or observation.')
    return result['summary']


def _interval(key, path, item, factor):
    empty = dict(log_numerator=[None,None], log_selection=[None,None])
    if path['status'].startswith('zero_'):
        return dict(key, status=path['status'], **empty, pre_available=True,
                    numerator_unknown=False, selection_unknown=False)
    if factor is None:
        return dict(key, status=path['status'], **empty, pre_available=False,
                    numerator_unknown=True, selection_unknown=True)
    row = dict(key, terminal=item, status=factor['status'], pre_available=not factor['unbounded_pre_indices'])
    for lane in ('numerator','selection'):
        row[lane+'_unknown'] = bool(factor[lane+'_unknown_indices'])
        row['log_'+lane] = [None if v is None else key['log_outer_weight']+v
                            for v in factor['log_'+lane+'_bounds']]
    return row


def _joint(spec, plan, events, partition):
    """Permit a product only under a separately declared, disjoint isolated-photon model."""
    if partition is None:
        return dict(status='dependence_not_modeled', log_ratio=None)
    ids = spec['selected_original_trigger_ids']
    W.require(partition['kind'] == 'gegi_event_observation_partition_v1' and
              partition['archive'] == plan['archive'] and partition['selected_original_trigger_ids'] == ids and
              [v['original_trigger_id'] for v in partition['events']] == ids and
              all(v['adc_sha256'] == e['archive_adc_sha256'] and v['record_sha256'] == e['archive_record_sha256']
                  and partition['onset_support_ns'] == e['anchor']['onset_support_ns']
                  for v,e in zip(partition['events'],plan['events'],strict=True)),
              'Use the identical measured contexts and pre-frame definition for the isolated-event model.')
    windows = sorted((v['first_sample_index'],v['stop_sample_index']) for v in partition['events'])
    if any(v['known_isolation_conflicts'] for v in partition['events']) or any(
            a[1] > b[0] for a,b in zip(windows, windows[1:])):
        return dict(status='unsupported_overlapping_or_conflicting_windows', log_ratio=None)
    missing = [v['original_trigger_id'] for v in events if not v['ratio_available']]
    return dict(status='unavailable_event_factors' if missing else 'conditional_model_numerically_unresolved',
                unavailable_original_ids=missing, physical_independence='assumed_for_this_model_only',
                log_ratio=None if missing else math.fsum(v['log_ratio'] for v in events))


def summarize_paths(spec, plan, rows, partition):
    """Apply spatial and terminal weights to both lanes before the original event condition."""
    results = []
    for point in spec['source_points']:
        events = []
        for tid in spec['selected_original_trigger_ids']:
            own = [v for v in rows if v['source_id'] == point['id'] and v['original_trigger_id'] == tid]
            stats = terminal.summarize(own)
            for name in ('numerator_unknown_indices','selection_unknown_indices','unbounded_pre_indices'):
                stats[name] = [own[i]['index'] for i in stats[name]]
            events.append(dict(original_trigger_id=tid, term_count=len(own), **stats))
        results.append(dict(source=point, events=events, joint=_joint(spec, plan, events, partition)))
    unavailable = {v['source']['id']:[dict(original_trigger_id=e['original_trigger_id'],reason=e['status'])
                                      for e in v['events'] if not e['ratio_available']] for v in results}
    reasons = {e['reason'] for group in unavailable.values() for e in group}
    status = ('unavailable_empty_sampled_selection' if reasons=={'empty_sampled_selection'} else
              'unavailable_missing_contributions' if reasons else 'numerically_unresolved')
    summary = dict(unavailable_by_source=unavailable, status=status,
        joint_status_by_source={r['source']['id']:r['joint']['status'] for r in results},
        term_count=len(rows), supplied_factors=sum('terminal' in r for r in rows), original_draws_per_event=spec['proposal']['count_per_event'],
        statuses=dict(Counter(v['status'] for v in rows)), source_position_mm=None, source_distance_mm=None,
        uncertainty=None, selection_reused_from_other_target=False)
    if 'position_guidance' in plan:
        summary['position_guidance'] = plan['position_guidance']
    return results,summary


def combine(declaration, output):
    read = studies._reader(W.ROOT)
    _, config = read(declaration)
    prepared, plan, spec = _inputs(config['prepared'], read)
    W.require(config['kind'] == KIND+'_combination' and config['dependence'] in
              ('retain_dependence','isolated_independent_photons'), 'Declare the physical dependence assumption.')
    partition = None
    if config['dependence'] == 'isolated_independent_photons':
        partition = shared.read(W.ROOT, config['observation_partition'])
    items = {v['index']:v['terminal'] for v in config['factors']}
    W.require(len(items) == len(config['factors']) and all(type(i) is int and i >= 0 for i in items)
              and all(type(v) is dict for v in items.values()), 'Use distinct original line-term indices.')
    rows = []
    for key, event, path in _terms(prepared, plan, spec, read):
        item = items.pop(key['index'], None)
        W.require(item is None or path['status'] == 'pending_terminal',
                  'Do not attach a factor to a physical zero or an unresolved geometry.')
        factor = _checked_factor(read,item,key,event,path,spec,plan,config['prepared']) if item is not None else None
        rows.append(_interval(key,path,item,factor))
    W.require(not items, 'A supplied terminal result has no matching original term.')
    results,summary = summarize_paths(spec,plan,rows,partition)
    shared.save(output, dict(kind=KIND, declaration=declaration, prepared=config['prepared'], rows=rows,
        sources=results, summary=summary, status=summary['status'], source_model=MODEL, dependence=config['dependence'],
        selected_original_trigger_ids=spec['selected_original_trigger_ids'], source_points=spec['source_points'],
        source_sha256={m:W.sha(W.ROOT/'tools'/m) for m in
                       ('gegi_incident_path_integral.py','gegi_passive_terminal_integral.py','gegi_study_artifacts.py')},
        scope='Fixed three-site nominal model. Line, order and direct/Al/air paths enter both joint sums before '
              'division. Empty slots remain unknown unless geometry proves a zero. No per-source normalization, '
              'model selection, independence evidence, numerical precision or source coverage inferred.'))
    return summary


def requirements(declaration, output):
    """Exact material inventory for the incoming paths, retaining all missing keys."""
    import gegi_passive_chain_geometry as geometry
    import gegi_passive_chain_rates as rates
    import gegi_passive_photon_chain as chain
    read = studies._reader(W.ROOT)
    _, config = read(declaration)
    W.require(config['kind'] == KIND+'_requirements_declaration', 'Bind one incident-path material inventory.')
    prepared, plan, spec = _inputs(config['prepared'], read)
    _, physical = read(spec['physical_context_experiment'])
    g = geometry.CanonicalMaterialPaths(W.ROOT, physical['physical_inputs']['geometry'])
    W.require(g.identity == plan['geometry_identity'], 'Use the same declared material paths.')
    coefficients = rates.ExactMaterialRates(W.ROOT, geometry_binding=g.identity['geometry'],
        passive_receipts=config['passive_rates'], ge_table_bindings=physical['physical_inputs']['rate_tables'])
    required, missing, rows = set(), set(), []
    for key, event, path in _terms(prepared,plan,spec,read):
        row = dict(index=key['index'], status=path['status'])
        rows.append(row)
        if path['status'] != 'pending_terminal':
            continue
        ev = chain.evaluate(geometry=g, source_mm=path['source_mm'], passive_mm=path['passive_mm'],
            active_vertices_mm=path['active_vertices_mm'], incident_keV=key['incident_keV'],
            rate_at=coefficients.rate_at, rate_identity=coefficients.identity)
        if ev['clock'] is not None:
            W.require(ev['clock']['source_to_first_active_flight_ns'] == path['source_to_first_active_flight_ns'],
                      'Retain the declared incident flight clock.')
        row.update(status=ev['status'], requirements=ev['required_material_energies'],
                   complete=ev['material_energy_requirements_complete'], missing=ev['missing_material_energies'])
        if ev['absorption_ledger'] is not None:
            incoming = ev['absorption_ledger']['vertices'][-1]['incoming_photon_keV']
            row.update(terminal_incoming_keV=incoming, outgoing_support_keV=[
                incoming/(1.+2.*incoming/ev['canonical_electron_rest_keV']),incoming])
        for name, target in (('requirements',required), ('missing',missing)):
            target.update((v['material'],v['energy_keV']) for v in row[name])
    energies = sorted({e for m,e in missing})
    summary = dict(status='missing_exact_material_data' if missing else
                   'unknown_incidence_geometry' if any(r['status'].startswith('unknown') for r in rows)
                   else 'available_incident_materials', term_count=len(rows), statuses=dict(Counter(r['status'] for r in rows)),
                   distinct_required_pairs=len(required), distinct_missing_pairs=len(missing),
                   missing_by_material=dict(Counter(m for m,e in missing)), distinct_missing_energies=len(energies),
                   new_rate_initializations=0,new_native=0,new_transport=0,new_adc=0,new_noise=0)
    shared.save(output, dict(kind=KIND+'_requirements', declaration=declaration, prepared=config['prepared'],
        summary=summary, terms=rows, missing_pairs=sorted(missing), missing_energies_keV=energies,
        rate_identity=coefficients.identity, source_sha256={Path(m.__file__).name:W.sha(m.__file__)
        for m in (chain,geometry,rates,chain.kinematics,chain.photon)} | {Path(__file__).name:W.sha(__file__)},
        scope='Incidence through the last incoming Ge energy, including the absorption coefficient. '
              'No outgoing energy nodes or exit rates are inferred. Missing rates cannot be treated as zero.'))
    return summary


def incidence(declaration, output):
    """Build the actual absorption inputs after an explicit update to the coefficient table.

    Only known geometry slots get a preparation. Each slot's immutable output is
    also its checkpoint. This command never launches native, ADC or noise work.
    """
    import gegi_passive_photon_prepare as physical

    root = W.ROOT
    read = studies._reader(root)
    config = shared.read(root, declaration)
    _, inventory = read(config['requirements'])
    prepared, plan, spec = _inputs(config['prepared'], read)
    original = inventory['rate_identity']
    W.require(config['kind'] == KIND+'_incidence_declaration' and config['requirements']['sha256']
              and inventory['kind'] == KIND+'_requirements' and inventory['prepared'] == config['prepared']
              and all(item in config['passive_rates'] for item in original['passive_receipts'])
              and original['geometry'] == plan['geometry_identity']['geometry'] and
              terminal.response._finite(config['horizon_ns']) and config['horizon_ns'] > 0,
              'Bind the original prepared slots, complete rate provenance and explicit native horizon.')
    shared.bound(root, config['native_request'])
    output_plan = output/'plan.json'
    final = output/'COMPLETE.json'
    if final.exists():
        result = W.read(final)
        W.require(result['declaration'] == declaration and result['plan'] == shared.binding(root,output_plan),
                  'Preserve an existing incidence completion.')
        return result['summary']
    W.require(output_plan.exists() or not output.exists() or not any(output.iterdir()),
              'Preserve other saved incidence outcomes.')
    modules = (physical, physical.chain, physical.geometry_module, physical.rates_module,
               physical.chain.photon, physical.chain.kinematics, physical.chain.bridge)
    shared.save(output_plan, dict(kind=KIND+'_incidence_plan', declaration=declaration,
        source_sha256={Path(m.__file__).name:W.sha(m.__file__) for m in modules}
        | {Path(__file__).name:W.sha(__file__)}, numpy_version=np.__version__))
    receipt = shared.binding(root, output_plan)
    rows = []
    for (key, event, path), prior in zip(_terms(prepared,plan,spec,read), inventory['terms'], strict=True):
        i = key['index']
        W.require(prior['index'] == i, 'Keep each original incidence index.')
        row = dict(index=i, status=path['status'], original_trigger_id=key['original_trigger_id'],
                   source_id=key['source_id'], inventory_status=prior['status'])
        rows.append(row)
        if path['status'] != 'pending_terminal':
            continue
        folder = output/'terms'/str(i)
        target = folder/'prepared.json'
        source = folder/'declaration.json'
        entry = dict(kind=physical.DECLARATION_KIND, source_id=key['source_id'], source_mm=path['source_mm'],
            source_model=physical.DIRECT_MODEL if path['passive_mm'] is None else physical.MODEL,
            history_id='incidence-'+receipt['sha256']+'-'+str(i), branch='absorption',
            passive_mm=path['passive_mm'], active_vertices_mm=path['active_vertices_mm'],
            incident_keV=key['incident_keV'], physical_context_experiment=spec['physical_context_experiment'],
            geometry=original['geometry'], passive_rates=config['passive_rates'], native_request=config['native_request'],
            event_id=key['original_trigger_id'], group_id=i, horizon_ns=config['horizon_ns'],
            incident_path_plan=receipt, incident_path_term=key)
        shared.save(source, entry)
        binding = shared.binding(root, source)
        if not target.exists():
            physical.prepare(root, source, target)
        value = W.read(target)
        W.require(value['declaration'] == binding and value['kind'] == physical.KIND and
                  value['history']['history_id'] == entry['history_id'] and
                  (value['history']['clock'] is None or value['history']['clock']['source_to_first_active_flight_ns']
                   == path['source_to_first_active_flight_ns']),
                  'Preserve the actual prepared source, path and first-active clock.')
        row.update(status=value['status'], prepared=shared.binding(root,target),
                   native_input_status=value['native_input']['status'],
                   first_active_absolute_ns=path['first_active_absolute_ns'],
                   missing_material_energies=value['evaluation']['missing_material_energies'])
    summary = dict(status='completed_incidence_preparation', term_count=len(rows),
                   statuses=dict(Counter(r['status'] for r in rows)),
                   native_inputs_ready=sum(r.get('native_input_status') == 'native_group_ready_proven_canonical_identity_frame'
                                           for r in rows), new_native=0, new_transport=0, new_noise=0, new_adc=0)
    if 'position_guidance' in plan:
        summary['position_guidance'] = plan['position_guidance']
    shared.save(final,dict(kind=KIND+'_incidence', declaration=declaration, prepared=config['prepared'],
        plan=receipt, terms=rows, summary=summary, scope='Nominal absorption densities and terminal incidence only. '
        'No prior on site count, fitted assignments, escape integration or selected-source inference.'))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    stages = dict(prepare=prepare, requirements=requirements, incidence=incidence, combine=combine)
    parser.add_argument('stage', choices=stages)
    parser.add_argument('--declaration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = W.ROOT
    source, output = args.declaration.resolve(), args.output.resolve()
    W.require(source.is_relative_to(root) and output.is_relative_to(root/'.local') and output != root/'.local',
              'Use a project declaration and local output.')
    item = shared.binding(root, source)
    result = stages[args.stage](item, output)
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
