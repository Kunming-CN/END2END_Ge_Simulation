"""Rao--Blackwellize physical-zero Poisson marks in a saved activity profile.

For the recognized complete Palm model Q=P_zero*Q_nonzero, every true-zero
mark has identically zero detector response and no guide support. Conditional
expectation integrates its activity RN factor to one. The new RN therefore
uses N_nonzero*log(a)-(a-1)*Lambda_nonzero, preserving the original complete
rosters, fixed activity grid, all population/noise denominators and unknowns.

No original full-RN profile is recomputed and no scientific producer is called.
Unsupported mark support or executed-code identity is rejected explicitly.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path

import gegi_population_activity_profile as full

W, refinement, integral = full.W, full.refinement, full.integral
KIND = 'gegi_saved_population_zero_marginal_profile_v1'
DECLARATION_KIND = KIND+'_declaration'
OPERATOR_KIND = 'gegi_physical_zero_poisson_conditioning_v1'
INHERITED = (*full.INHERITED, 'source_refinement', 'source_refinement_completion',
             'source_plan', 'activity_grid', 'baseline_grid_index', 'activity_measure')
SCOPE = ('Physical-zero-mark Rao--Blackwell conditional expectation under the same saved finite '
    'complete-parent/independent initial-inventory model, Palm q, ADC union, quiet clock and noise q. '
    'Only the independent zero-mark Poisson RN factor is integrated to one; original zero records, '
    'IDs/counts and every original denominator remain. Native failures and out-of-window nonzero '
    'marks remain nonzero, including unknown contributions. New nonzero RN arithmetic does not '
    'establish observed variance improvement, stability, source accuracy, activity posterior, '
    'best activity/source, calibrated interval or coverage; all numerical/model limits remain unresolved.')
SUPPORTED = {
    'tools/gegi_empirical_parent_history.py': {
        '9909baa5df4221f2c0d27fdc3e8229b063243701f383a9615a3f2d4c8327269e': 'bbfc40751c1a7c025943d77b44890291b76cdda1',
        '72fcd67295048b75ffdc7d72779271dff6c5568e68e3259f7b8518268e9962f2': None},
    'tools/gegi_parent_population.py': {
        'c368a6d8937cbbdc46e0ed4a0686a6aeeef854016a0228d29177c069f8c768ea': 'bbfc40751c1a7c025943d77b44890291b76cdda1',
        'a03bb63edafb4e98bc2ae5eab4117aa0232be125a95d934b967e6ab252e85ba5': None},
    'tools/gegi_inventory_population.py': {
        'be27da133a27f6af934ba313e61f4bcee56518f7c4825b309e05df5eacf0229d': None,
        '10f843646637dc0ba09c8162fa30b76cd7c371b3a4454d687a6421a046f9b556': None},
    'tools/gegi_parent_history_response.py': {
        '874e074620998281cf3106221133804ef599e8b8cd308faac00c4048397c98bf': None},
    'tools/gegi_population_importance.py': {
        '27091f71e679068d4bce00ced74899bf5ca3903aded0d941f4efc213f6c30210': '2a28cc13bb08627ac1ce5177328ecd05a3bc66c5',
        '8ac71f7046699a8083f6ca3ccc1c462625cb0920ced70e75d12fdb62ff575b42': None},
    'tools/gegi_population_joint_adc.py': {
        '1c56620625bf480e299a7f3e6c9af1bfe15d2d80f23aed99eb7e217cd0b1c939': None},
    'tools/gegi_population_selection_importance.py': {
        'a21ee047ead1f6e6f962725be271131af8e08d7abf3658d16ee8175661e6372f': None},
}


def _record_sha(record):
    return sha256(json.dumps(record, sort_keys=True, separators=(',', ':'),
        ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _support(root, read, bound, profile, proposal, source_evidence):
    """Recognize actual code versions and all fixed guide marks, never labels alone."""
    W.require(proposal['kind'] == integral.PROPOSAL_KIND and 0. < proposal['epsilon'] < 1.
        and proposal['target_population'] == profile['target_population']
        and proposal['selected_original_trigger_ids'] == profile['selected_original_trigger_ids']
        and type(proposal['guides']) is list and proposal['guides'],
        'Unsupported zero marginal: require every bound guide of the complete Palm proposal and its original prior floor.')
    W.require(set(source_evidence) == set(SUPPORTED), 'Explicitly bind each executed semantic role, historical snapshot/version or current matching bytes.')
    versions, executed = [], {}
    for key, evidence in source_evidence.items():
        digest = evidence['source_sha256']
        W.require(digest in SUPPORTED[key], 'Unsupported executed zero-mark semantics: '+key)
        if 'source_file' in evidence:
            W.require(evidence['source_file']['sha256'] == digest, 'The source/snapshot bytes must match the executed hash.')
            bound(evidence['source_file'])
        else:
            W.require(SUPPORTED[key][digest] is not None and evidence.get('git_commit') == SUPPORTED[key][digest],
                'Bind the explicitly inspected exact historical Git version; unknown producer versions are unsupported.')
        versions.append({'source_ref': key, **deepcopy(evidence),
            'semantic_role': 'Recognized actual zero classification, strict fixed-mark Palm support or additive mean-only response/ADC/noise role; not a current-code substitution for historical execution.'})
        executed[key] = digest
    catalog, families, libraries = {}, [], []
    for family in profile['activity_measure']['families']:
        library = read(family['library']); records_path = bound(library['records'])
        with records_path.open(encoding='utf-8-sig') as stream:
            records = [json.loads(line) for line in stream]
        n = library['initial_parent_count']
        W.require(n == family['initial_mark_count'] == len(records)
            and [row['parent_id'] for row in records] == list(range(n))
            and library['role'] == 'independently_declared_forward_source_library'
            and library['selection'] == 'all_initial_source_parents_before_detector_readout',
            'Zero marginal requires a complete original all-parent 1/N library, never an accepted or response-selected subset.')
        zero, nonzero = [], []
        for record in records:
            W.require(record['source_parent_identity'] == [library['library_id'], record['parent_id']]
                and type(record['transport_event']['steps']) is list,
                'A physical mark must keep its exact complete original identity and actual deposit rows.')
            if not record['transport_event']['steps']:
                W.require(not record['native_groups'], 'Unsupported: a true zero-deposit mark has native groups.')
                zero.append(record['parent_id'])
            else:
                nonzero.append(record['parent_id'])
        key = (family['family_kind'], family['family_id'])
        W.require(key not in catalog, 'Each typed source family must occur once.')
        entry = {'family': family, 'library': library, 'records': records,
            'zero_ids': set(zero), 'nonzero_ids': set(nonzero)}
        catalog[key] = entry
        mass = len(nonzero)/n
        families.append({**deepcopy(family), 'zero_mark_count': len(zero), 'nonzero_mark_count': len(nonzero),
            'zero_mark_mass': len(zero)/n, 'nonzero_mark_mass': mass,
            'baseline_nonzero_integrated_intensity': family['baseline_integrated_intensity']*mass})
        libraries.append({'family_kind': key[0], 'family_id': key[1], 'library': deepcopy(family['library']),
            'records': deepcopy(library['records']), 'initial_mark_count': n,
            'zero_original_parent_ids': zero, 'nonzero_original_parent_ids': nonzero,
            'classification': 'Only empty original transport_event.steps and no native_groups. Not native qualification or response in the observation window.',
            'mark_measure': 'Every original parent has mass 1/N; zero/nonzero mass is its full-library cardinality/N.'})
    guides = []
    for guide in proposal['guides']:
        key = (guide['family_kind'], guide['family_id']); pid = guide['library_parent_id']
        W.require(key in catalog and pid in catalog[key]['nonzero_ids'],
            'Unsupported zero marginal: a real Palm guide has support on a physical-zero or unknown mark.')
        entry = catalog[key]; record = entry['records'][pid]; document = read(guide['kernel']['proposal'])
        if guide['kernel']['document_kind'] == 'wrapped':
            model = document['model']
            W.require(document['bindings']['parent_id'] == pid
                and document['bindings']['source_library_binding'] == entry['family']['library'],
                'A guide wrapper changed its fixed original library mark.')
        else:
            W.require(guide['kernel']['document_kind'] == 'descriptor', 'Use a known bound onset-kernel document.')
            model = document
        identity = model['parent_identity']; origin = identity['record_source']
        W.require(model['input_identity']['source_library_binding'] == entry['family']['library']
            and guide['source_library_binding'] == entry['family']['library']
            and identity['parent_id'] == pid and identity['deposition_status'] == 'nonzero_deposit'
            and identity['source_parent_identity'] == record['source_parent_identity']
            and origin['records'] == entry['library']['records'] and origin['ordinal'] == pid
            and origin['original_record_sha256'] == _record_sha(record),
            'A guide must match actual nonempty original deposit rows and exact complete-record bytes, not a nonzero label alone.')
        guides.append({'guide_id': guide['id'], 'family_kind': key[0], 'family_id': key[1],
            'library_parent_id': pid, 'kernel': deepcopy(guide['kernel']['proposal']),
            'library': deepcopy(entry['family']['library']), 'record_source': deepcopy(origin),
            'actual_transport_steps_nonempty': True, 'guide_density_on_all_physical_zero_marks': 0.})
    return catalog, families, executed, {'code_versions': versions, 'library_mark_support': libraries,
        'guide_support': guides, 'response_invariance': [],
        'factorization': 'The recognized Palm Q/P=epsilon+(1-epsilon)*product_k R_k depends only on nonzero-mark points because all fixed guide marks are nonzero. Independent Poisson marking/thinning gives Q=P_zero*Q_nonzero. The saved likelihood/selector/noise proposal depend on the shared mean, unchanged by every identically-zero mark.'}


def _check_response(read, source_row, census, catalog, proof, executed):
    """Match every realized zero ID to its saved exact-zero response receipt."""
    roster = read(source_row['population_roster']); parent = read(roster['new_parent_roster'])
    response = read(source_row['response']); weight = read(source_row['weight'])
    numerator = read(source_row['numerator']); selection = read(source_row['new_selection'])
    W.require(weight['source_sha256']['tools/gegi_population_importance.py'] == executed['tools/gegi_population_importance.py']
        and weight['proposal'] == roster['importance_sampling']['proposal']
        and all(response['source_sha256'][name] == executed[name] for name in
            ('tools/gegi_empirical_parent_history.py', 'tools/gegi_parent_population.py',
             'tools/gegi_inventory_population.py', 'tools/gegi_parent_history_response.py'))
        and numerator['source_sha256']['tools/gegi_population_joint_adc.py'] == executed['tools/gegi_population_joint_adc.py']
        and selection['algorithm_source_sha256']['tools/gegi_population_selection_importance.py'] == executed['tools/gegi_population_selection_importance.py']
        and selection['common_target'] == numerator['common_target']
        and numerator['common_target']['population_response'] == source_row['response']
        and response['identity']['population_roster'] == source_row['population_roster'],
        'Unsupported zero marginal: actual saved producer/response/noise-target identity differs from the recognized factorization evidence.')
    actual, counts = [], {}
    for kind, entries, receipts, source_key, ordinal_key, receipt_key in (
        ('new_parent', parent['parents'], response['identity']['new_parent_response']['parents'],
            'source_id', 'population_parent_id', 'parent_response'),
        ('initial_inventory', roster['initial_daughters'], response['identity']['initial_daughter_responses'],
            'inventory_id', 'population_daughter_id', 'daughter_response')):
        W.require(len(entries) == len(receipts), 'Every original zero/nonzero population record must retain its saved response slot.')
        for entry, saved in zip(entries, receipts, strict=True):
            key = (kind, entry[source_key]); category = catalog[key]
            pid = entry['library_parent_id']; zero = pid in category['zero_ids']; receipt = saved[receipt_key]
            W.require(saved[ordinal_key] == entry[ordinal_key] and pid in category['zero_ids'] | category['nonzero_ids']
                and entry['deposition_status'] == ('zero_deposit' if zero else 'nonzero_deposit')
                and receipt['zero_input'] is zero,
                'Keep raw mark classification and exact saved population IDs; native failure or late nonzero input cannot be marginalized as zero.')
            tally = counts.setdefault(key, {'zero': [], 'nonzero': []})
            tally['zero' if zero else 'nonzero'].append(entry[ordinal_key])
            if zero:
                W.require(receipt['status'] == 'available_zero_input_response' and receipt['native_groups'] == 0
                    and not receipt['unavailable_components']
                    and receipt['source_sha256']['tools/gegi_parent_history_response.py'] == executed['tools/gegi_parent_history_response.py'],
                    'A zero-mark response must be the executed constant-zero branch, not a failed or window-zero native trace.')
    for family_count in census['family_counts']:
        key = (family_count['family_kind'], family_count['family_id']); tally = counts.get(key, {'zero': [], 'nonzero': []})
        W.require(family_count['zero_deposit_count'] == len(tally['zero'])
            and family_count['nonzero_deposit_count'] == len(tally['nonzero'])
            and family_count['complete_count'] == len(tally['zero'])+len(tally['nonzero']),
            'The saved full-RN census must retain all realized raw zero/nonzero marks.')
        actual.append({'family_kind': key[0], 'family_id': key[1],
            'zero_original_population_ids': tally['zero'], 'nonzero_original_population_ids': tally['nonzero']})
    proof['response_invariance'].append({'population_id': source_row['id'],
        'population_roster': deepcopy(source_row['population_roster']), 'response': deepcopy(source_row['response']),
        'numerator': deepcopy(source_row['numerator']), 'selection': deepcopy(source_row['new_selection']),
        'weight': deepcopy(source_row['weight']), 'original_population_mark_ids': actual,
        'zero_response_branch_verified': True, 'new_response_or_likelihood_evaluations': 0})


def _point(source_point, baseline, families):
    point = deepcopy(source_point)
    point['status'] = 'numerically_unresolved_zero_marginal_activity_grid_point'
    point['zero_marginal_operator'] = OPERATOR_KIND
    if point['is_baseline']:
        return point  # Includes original rows, N/S/ratio/error without arithmetic.
    scales = full._scales(point)
    by_family = {(row['family_kind'], row['family_id']): row for row in families}
    rows = deepcopy(baseline['rows']); censuses = deepcopy(baseline['population_rows'])
    for row, census in zip(rows, censuses, strict=True):
        terms = []
        for old in census['family_counts']:
            family = by_family[(old['family_kind'], old['family_id'])]; a = scales[family['scale_source_id']]
            count = old['nonzero_deposit_count']; intensity = family['baseline_nonzero_integrated_intensity']
            counted = 0. if a == 1. else count*math.log(a)
            compensator = 0. if a == 1. else (a-1.)*intensity
            terms.append({**deepcopy(old), 'scale': a, 'rn_count': count,
                'rn_baseline_integrated_intensity': intensity,
                'count_log_scale': counted, 'compensator_change': compensator,
                'log_density_ratio_term': counted-compensator,
                'zero_process_rn_conditional_expectation': 1.})
        log_rn = math.fsum([term['count_log_scale'] for term in terms]+[-term['compensator_change'] for term in terms])
        W.require(math.isfinite(log_rn), 'The nonzero activity RN log factor must remain finitely representable.')
        for key in ('log_importance_weight', 'log_weighted_numerator', 'log_unknown_numerator_upper',
                    'log_weighted_selection', 'log_unknown_selection_upper'):
            if row[key] is not None:
                row[key] += log_rn
                W.require(math.isfinite(row[key]), 'Keep every reweighted known/unknown log term without underflow clipping.')
        census.update(log_radon_nikodym=log_rn, family_terms=terms,
            count_log_scale_sum=math.fsum(term['count_log_scale'] for term in terms),
            compensator_change_sum=math.fsum(term['compensator_change'] for term in terms),
            zero_marginal_operator=OPERATOR_KIND,
            count_role='RN uses all physical nonzero marks only; complete original zero counts/IDs remain in family_counts and bound rosters.')
    n = baseline['population_count']; unknown_n = baseline['numerator']['unknown_population_ids']; unknown_s = baseline['selection']['unknown_population_ids']
    def lane(known, upper, unknown):
        return integral._mean([row[known] for row in rows if row[known] is not None],
            [row[upper] for row in rows if row[upper] is not None], n, deepcopy(unknown))
    numerator = lane('log_weighted_numerator', 'log_unknown_numerator_upper', unknown_n)
    selection = lane('log_weighted_selection', 'log_unknown_selection_upper', unknown_s)
    point.update(rows=rows, population_rows=censuses, numerator=numerator, selection=selection,
        conditional_diagnostic=full._ratio(numerator, selection),
        numerical_error=refinement._paired(rows, numerator['log_known_estimate'], selection['log_known_estimate'], bool(unknown_n or unknown_s)),
        concentration={'outer_importance': full._concentration([row['log_importance_weight'] for row in rows], n),
            'numerator': full._concentration([row['log_weighted_numerator'] for row in rows], n, unknown_n),
            'selection': full._concentration([row['log_weighted_selection'] for row in rows], n, unknown_s)})
    return point


def summarize(root, declaration):
    root = Path(root).resolve()
    W.require(declaration.get('kind') == DECLARATION_KIND, 'Declare an independent physical-zero marginal activity profile.')
    read, bound, dependencies = refinement._reader(root)
    profile = read(declaration['activity_profile']); saved = read(profile['source_refinement'])
    W.require(profile['kind'] == full.KIND
        and all(declaration[key] == profile[key] for key in
            ('source_refinement', 'target_population', 'selected_original_trigger_ids', 'activity_grid')),
        'Preserve the sealed full-RN profile, exact original target/IDs and its same predeclared finite grid.')
    receipt = read(profile['source_refinement_completion'])
    W.require(receipt['result'] == profile['source_refinement'] and receipt['plan'] == profile['source_plan']
        and saved['kind'] == refinement.KIND and saved['population_count'] == profile['population_count']
        and all(profile[key] == saved[key] for key in full.INHERITED),
        'The original complete refinement and all physical/common-measure identities must remain bound.')
    baseline = profile['points'][profile['baseline_grid_index']]
    W.require(baseline['is_baseline'] and all(scale == 1. for scale in full._scales(baseline).values())
        and all(baseline[key] == saved[key] for key in ('rows', 'numerator', 'selection', 'conditional_diagnostic', 'numerical_error'))
        and [point['id'] for point in profile['points']] == [point['id'] for point in profile['activity_grid']]
        and len(baseline['population_rows']) == len(saved['rows']) == saved['population_count'],
        'Baseline must be a verbatim copy of the sealed original weighted estimates and complete row census.')
    proposal = read(profile['proposal'])
    catalog, families, executed, proof = _support(root, read, bound, profile, proposal, declaration['executed_source_evidence'])
    for source_row, census in zip(saved['rows'], baseline['population_rows'], strict=True):
        W.require(source_row['id'] == census['id'], 'Keep all original population IDs in their original order.')
        _check_response(read, source_row, census, catalog, proof, executed)
    points = [_point(point, baseline, families) for point in profile['points']]
    return {'kind': KIND, 'status': 'numerically_unresolved_zero_marginal_activity_profile',
        'activity_profile': deepcopy(declaration['activity_profile']),
        **{key: deepcopy(profile[key]) for key in INHERITED},
        'zero_marginalization': {'kind': OPERATOR_KIND, 'status': 'supported_exact_physical_zero_marginal',
            'families': families, 'proof': proof,
            'law': 'E_Q[full activity RN | complete nonzero marked pattern]=exp(sum_f[N_nonzero,f log(a_source)-(a_source-1)*Lambda_f*mass_nonzero,f]).',
            'zero_integral': 'Independent physical-zero Poisson RN integrates exactly to one under original P_zero. No population, zero record or denominator is deleted.',
            'inventory_rule': 'Initial Ba death process stays independent and receives its associated Cs scale; its saved Lambda is thinned by its own original library mass, never merged into new Cs parents.'},
        'points': points, 'grid_pair_covariance': full._grid_covariance(points),
        **full._background_marginal(points,profile.get('background_marginal',{}).get('prior')),
        'input_bindings': list(dependencies.values()),
        'source_sha256': {'tools/'+Path(full.__file__).name: W.sha(full.__file__),
                         'tools/gegi_paired_log_moments.py': W.sha(full.paired.__file__),
                         'tools/'+Path(__file__).name: W.sha(__file__)},
        'new_population_draws': 0, 'new_transport': 0, 'new_native': 0, 'new_noise': 0,
        'new_scores': 0, 'new_normalizations': 0, 'old_full_profile_recomputed': False, 'scope': SCOPE}


def write_profile(root, declaration_path, output):
    root, declaration_path, output = (Path(path).resolve() for path in (root, declaration_path, output))
    W.require(declaration_path.is_relative_to(root) and output.is_relative_to(root/'.local'),
              'Save the explicit zero-marginal declaration and independent result inside this project.')
    item = refinement.binding(root, declaration_path)
    result = summarize(root, W.read(declaration_path)); result['declaration'] = item
    W.require(refinement.binding(root, declaration_path) == item, 'The fixed zero-marginal declaration changed.')
    refinement._save(output, result)
    return {'kind': KIND, 'status': result['status'], 'result': refinement.binding(root, output),
            'points': len(result['points']), 'new_population_draws': 0, 'new_native': 0, 'new_noise': 0, 'new_scores': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('profile',))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--declaration', type=Path, required=True); parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_profile(args.root, args.declaration, args.output), allow_nan=False))


if __name__ == '__main__':
    main()
