"""Fixed-atom N=2 box-and-ray support component for a declared mixed q.

Only the already saved covering box is reused.  The first vertex is uniform
in that box; the second is an isotropic ray with uniform radius to its BOX
exit.  Escape E2 is uniform in [0,E0), onset in [-40,20] ns.  The existing
geometry logq supplies 1/(V*4*pi*Lexit*r^2*60), additionally 1/E0 for escape.
The atom is fixed (q_atom=1); the unchanged identity-aware target alone decides
its actual physical mass/support.  No KN energy/atom draw, old history weight,
selection, fit, new box extrema, native response or field solve is used.

This component is normalized on its own box/energy/time domain, not all R^d.
It covers the current positive N=2 target support when the real geometry agrees
and the independently declared target onset lies in [-40,20] ns.  That timing
condition is coverage metadata, never a replacement physical prior or a gate
on a full-support mixed q.  Original cells guide native fitting and do not cut
this physical-coordinate support.  This donor-only component is not a target.
"""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path

import numpy as np

import scenario_workflow as W

KIND = 'gegi_fixed_atom_box_ray_proposal_v1'
AVAILABLE = 'available_numerical_physical_proposal'
ONSET_SUPPORT_NS = [-40., 20.]
SCOPE = ('One normalized numerical N=2 box-and-ray/uniform-energy support component '
    'for the independently bound fixed-atom target. All cells, source/line/atom/order, '
    'original ADC/native/clock and box identities remain. It supplies no new physical '
    'model, atom mass, source/line/branch/order prior, target selection, fit, covariance '
    'or convergence. It has bounded proposal support, and is not a full-Rd Student-t '
    'or an eligible target model. Failed numerical draws remain unknown, never redrawn.')


class _Unavailable(ValueError):
    pass


def _need(condition, message):
    if not condition:
        raise _Unavailable(message)


def _pointed_box(document, pointer):
    """Read the explicit existing box pointer and its containing proposal."""
    _need(type(pointer) is str and pointer.startswith('/') and pointer.endswith('/box'),
        'Select the saved box with an explicit JSON pointer ending in /box')
    tokens = [token.replace('~1', '/').replace('~0', '~') for token in pointer[1:].split('/')]
    parent = document
    for token in tokens[:-1]:
        parent = parent[int(token)] if isinstance(parent, list) else parent[token]
    return deepcopy(parent[tokens[-1]]), parent


def component_model(root, target_model_binding, box_binding):
    """Read a real target and {document:{ref,sha256},json_pointer} saved box.

    Only metadata and the existing geometry proposal constructor with an
    explicitly supplied box are used.  Its covering_box/linprog path is never
    called.  Unsupported N, missing identities or another geometry stay
    unavailable; no alternative box or physical target is substituted.
    """
    import gegi_geometry_history_proposal as geometry
    import gegi_photon_chain_proposal_mixture as mixture

    root = Path(root).resolve(); files = {}; documents = {}
    base = {'kind': KIND, 'status': 'unavailable_physical_proposal',
        'donor_only': True, 'target_model_eligible': False,
        'target_model': deepcopy(target_model_binding), 'box_binding': deepcopy(box_binding),
        'target_model_status': None, 'target_provenance': {'target_model': deepcopy(target_model_binding),
            'proposal_source_kind': None, 'fit_complete': None, 'saved_case_complete': None, 'fit_plan': None},
        'stratum': None, 'identity': None,
        'compatibility_contract': None, 'guidance_origin': None, 'geometry_proposal': None,
        'input_bindings': [], 'onset_support_ns': list(ONSET_SUPPORT_NS), 'q_atom': 1.,
        'source_sha256': {'tools/'+Path(__file__).name: W.sha(__file__),
            'tools/gegi_geometry_history_proposal.py': W.sha(geometry.__file__),
            'tools/gegi_photon_continuation.py': W.sha(geometry.photon.__file__),
            'tools/gegi_photon_chain_proposal_mixture.py': W.sha(mixture.__file__)}, 'scope': SCOPE}

    def bound(item):
        _need(type(item) is dict and set(item) == {'ref', 'sha256'}, 'Use exact existing ref/SHA256 input bindings')
        path = W.safe_path(root, item['ref'])
        if item['ref'] not in files:
            _need(path.is_file() and W.sha(path) == item['sha256'], 'A declared target/box input is missing or changed: '+item['ref'])
            files[item['ref']] = deepcopy(item)
        else:
            _need(files[item['ref']] == item, 'One input path has conflicting bindings')
        return path

    def read(item):
        path = bound(item)
        if item['ref'] not in documents:
            documents[item['ref']] = W.read(path)
        return documents[item['ref']]

    try:
        target = read(target_model_binding); base['target_model_status'] = target.get('status')
        _need(target.get('kind') in (mixture.single.KIND, mixture.saved.KIND) and target.get('donor_only') is not True,
            'Use a real fixed-stratum target model, never an atom-less donor or a mixture as a substitute target')
        inputs, contract, provenance = mixture._metadata(target, read, bound)
        provenance['target_model'] = deepcopy(target_model_binding)
        base.update(target_provenance=provenance, stratum=deepcopy(target['stratum']), identity=deepcopy(target['identity']),
            source_inputs=inputs, compatibility_contract=contract, original_trigger_id=target['original_trigger_id'],
            parameter_order=deepcopy(target['parameter_order']), parameter_units=deepcopy(target['parameter_units']))
        stratum = target['stratum']; n = stratum['vertex_count']; branch = stratum['branch']
        _need(n == 2 and branch in ('absorption', 'escape'), 'This exact saved box-and-ray component supports N=2 only')
        _need(type(box_binding) is dict and set(box_binding) == {'document', 'json_pointer'},
            'Bind the existing box document and its explicit JSON pointer; no new box is inferred')
        document = read(box_binding['document']); box, parent = _pointed_box(document, box_binding['json_pointer'])
        original_geometry = document['physical_inputs']['geometry']; bound(original_geometry)
        _need(original_geometry['sha256'] == inputs['geometry']['sha256'] and
            parent['kind'] in (geometry.KIND, 'gegi_kn_box_history_proposal_v1'),
            'The saved covering box must belong to the same actual geometry as the target')
        lower, upper = np.asarray(box['lower_mm'], dtype=float), np.asarray(box['upper_mm'], dtype=float)
        _need(lower.shape == upper.shape == (3,) and np.isfinite(lower).all() and np.isfinite(upper).all() and
            np.all(lower < upper) and type(box['volume_mm3']) in (int, float) and
            math.isfinite(box['volume_mm3']) and box['volume_mm3'] > 0. and
            type(box['halfspace_sha256']) is str and len(box['halfspace_sha256']) == 64 and
            len(box['linear_extrema']) == 3,
            'Keep the complete finite stored covering box, outward bounds and halfspace/extrema identity')
        # Supplying box prevents the existing constructor from computing extrema.
        proposal = geometry.proposal_model(None, branch, stratum['incident_keV'], box=box)
        _need(proposal['onset_support_ns'] == ONSET_SUPPORT_NS and
            len(proposal['latent_order']) == len(target['parameter_order']), 'The original normalized spatial/energy/time coordinate layout changed')
        base.update(status=AVAILABLE, geometry_proposal=proposal,
            guidance_origin={'kind': 'saved_covering_box_only', 'box_binding': deepcopy(box_binding),
                'geometry': deepcopy(original_geometry), 'halfspace_sha256': box['halfspace_sha256'],
                'parent_proposal_kind': parent['kind'], 'parent_incident_keV': parent.get('incident_keV'),
                'parent_branch': parent.get('branch'), 'inherited_old_fields': ['box'],
                'old_kn_energy_atom_selection_or_history_weights_inherited': False},
            coverage_contract={'vertex_count': 2, 'position_domain': 'Both ordered vertices in the saved box covering the exact target Ge geometry.',
                'escape_energy_domain_keV': [0., stratum['incident_keV']] if branch == 'escape' else None,
                'onset_support_ns': list(ONSET_SUPPORT_NS), 'full_Rd_support': False,
                'positive_physical_support_coverage': 'Covers positive N=2 fixed-target spatial/energy support; complete target-time coverage holds if its separately declared onset support lies within [-40,20] ns.',
                'coverage_is_not_target_prior_or_prepare_gate': True, 'cells_restrict_physical_support': False},
            measure_contract={'positions': 'd3r_first d3r_second in mm^6',
                'terminal_energy': 'dE_second in keV' if branch == 'escape' else 'none; absorption energy is fixed by the physical target',
                'onset': 'dt in ns', 'atom': 'Fixed original identity, q_atom=1; its physical conditional mass remains only in target rho.',
                'line_branch_order_prior_inserted': False},
            density_rule='q=1/(Vbox*4*pi*L_box_exit*|r_second-r_first|^2*60 ns), additionally divided by incident_keV for escape.')
    except (_Unavailable, OSError, KeyError, IndexError, ValueError, TypeError, W.ControlError) as error:
        base.update(status='unavailable_physical_proposal', reason=str(error))
    return {**base, 'input_bindings': list(files.values())}


def _available(model):
    if (model.get('kind') != KIND or model.get('status') != AVAILABLE or
        model.get('donor_only') is not True or model.get('target_model_eligible') is not False):
        raise ValueError('Use the available declared N=2 physical-support component, not a target model')
    return model['geometry_proposal']


def logq(model, free_vector):
    """Exact existing normalized density; outside this component is -infinity."""
    import gegi_geometry_history_proposal as geometry
    value = float(geometry.logq(_available(model), free_vector))
    if math.isnan(value) or value == math.inf:
        raise ValueError('The physical-support proposal density is numerically unavailable, not a target zero')
    return value


def draw(model, rng):
    """One draw in the caller's PCG64 stream, without an atom coordinate/retry.

    Return {free_vector, raw_draw, reason}.  Numeric failures retain the raw open-
    unit draws/RNG states and return free_vector=None.  No native or physical
    target support decision occurs; outside-Ge samples are not rejected.
    """
    import gegi_geometry_history_proposal as geometry

    proposal = _available(model)
    if not isinstance(rng, np.random.Generator) or type(rng.bit_generator) is not np.random.PCG64:
        raise ValueError('Pass the caller-owned single NumPy PCG64 stream')
    before = deepcopy(rng.bit_generator.state); denominator = float(2**53)
    integers = {'first': rng.integers(1, 2**53, size=3).tolist(),
        'cosine': int(rng.integers(1, 2**53)), 'azimuth': int(rng.integers(1, 2**53)),
        'radius': int(rng.integers(1, 2**53))}
    if proposal['branch'] == 'escape':
        integers['energy'] = int(rng.integers(1, 2**53))
    integers['onset'] = int(rng.integers(1, 2**53))
    units = {key: [value/denominator for value in raw] if isinstance(raw, list) else raw/denominator
        for key, raw in integers.items()}
    raw = {'open_unit_integer_bounds': [1, 2**53-1], 'open_unit_denominator': 2**53,
        'uniform_integers': integers, 'uniforms': units, 'rng_before': before,
        'rng_after': deepcopy(rng.bit_generator.state), 'atom_coordinate_drawn': False}
    try:
        box = proposal['box']; lower = np.asarray(box['lower_mm']); upper = np.asarray(box['upper_mm'])
        first = lower+np.asarray(units['first'])*(upper-lower)
        cosine = 2.*units['cosine']-1.; phi = 2.*math.pi*units['azimuth']
        sine = math.sqrt(max(0., 1.-cosine*cosine))  # The existing isotropic-ray rule.
        direction = np.asarray([sine*math.cos(phi), sine*math.sin(phi), cosine])
        exit_distance = float(geometry.photon.exit_distance_mm(geometry._box_halfspaces(box), first, direction))
        radius = units['radius']*exit_distance; second = first+radius*direction
        energy = units['energy']*proposal['incident_keV'] if proposal['branch'] == 'escape' else None
        onset = ONSET_SUPPORT_NS[0]+units['onset']*60.
        free = first.tolist()+second.tolist()+([energy] if proposal['branch'] == 'escape' else [])+[onset]
        if not np.isfinite(free+direction.tolist()+[exit_distance, radius]).all():
            raw['unrepresentable_ray_values'] = {'free_vector': repr(free),
                'direction': repr(direction.tolist()), 'box_exit_mm': repr(exit_distance), 'radius_mm': repr(radius)}
            return {'free_vector': None, 'raw_draw': raw,
                'reason': 'The original open-unit draw produced nonfinite ray values; their encodings are retained without clipping or redrawing.'}
        raw.update(first_mm=first.tolist(), second_mm=second.tolist(), cosine=cosine, azimuth_rad=phi,
            ray_direction=direction.tolist(), ray_box_exit_mm=exit_distance, sampled_radius_mm=radius,
            actual_radius_mm=math.dist(first, second), second_deposit_keV=energy, onset_ns=onset)
        if (not np.isfinite(free).all() or not math.isfinite(exit_distance) or exit_distance <= 0. or
            not 0. < radius <= exit_distance or raw['actual_radius_mm'] <= 0. or
            np.any(first < lower) or np.any(first > upper) or np.any(second < lower) or np.any(second > upper) or
            proposal['branch'] == 'escape' and not 0. < energy < proposal['incident_keV']):
            return {'free_vector': None, 'raw_draw': raw,
                'reason': 'The original box-and-ray draw is not numerically representable on its declared support; retained without clipping or redrawing.'}
        component_logq = float(geometry.logq(proposal, free))
        raw['component_logq'] = component_logq if math.isfinite(component_logq) else None
        if not math.isfinite(component_logq):
            raw['component_logq_numeric_encoding'] = repr(component_logq)
            return {'free_vector': None, 'raw_draw': raw,
                'reason': 'The original draw has no finite density after the exact existing ray-coordinate reconstruction; retained as numerical unknown.'}
        return {'free_vector': free, 'raw_draw': raw, 'reason': None}
    except (ValueError, OverflowError, FloatingPointError, W.ControlError) as error:
        return {'free_vector': None, 'raw_draw': raw, 'reason': str(error)}
