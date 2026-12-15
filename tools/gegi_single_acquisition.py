"""Joint availability for the original single-view count-stop acquisition."""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from gegi_observation_control import preserve
from scenario_workflow import ROOT, read, require, safe_path, sha

KIND = 'gegi_single_acquisition_outcome_v1'


def local(ref):
    path = safe_path(ROOT,ref['ref'])
    require(ref['ref'].startswith('.local/') and sha(path)==ref['sha256'],
            'Keep the acquisition and each original evidence file together.')
    return read(path)


def assemble(cfg,load=local):
    """Join distinct observation models by acquisition and card identities, never by score."""
    require(cfg['kind']==KIND+'_declaration','Use a single acquisition outcome declaration.')
    acquisition,observed = load(cfg['acquisition']),load(cfg['observed'])
    refs = cfg['results']
    data = {k:load(v) for k,v in refs.items()}
    events,spectra = data['line_topologies'],data['clock_spectra']
    coarse,validation = data['count_stop_mixture'],data['mixed_count_holdout']
    conditional,bands,pulses = data['response_selection'],data['strip_ray_bands'],data['strip_pulses']
    require(observed['report']==cfg['acquisition']==load(coarse['declaration'])['acquisition']
            and observed['archive']==cfg['archive']==conditional['archive']==pulses['archive']
            and events['single']==cfg['observed'] and events['spectra']==spectra['spectra']
            and spectra['original']==observed['summary'] and pulses['bands']==refs['strip_ray_bands']
            and load(validation['declaration'])['model']==refs['count_stop_mixture']
            and spectra['positions_mm']==coarse['positions_mm']==validation['positions_mm'],
            'Combine only the same single-view recording, position hypotheses and independent comparisons.')
    cards = observed['cards']
    ids = [c['id'] for c in cards]
    candidates = [c['id'] for c in cards if c['candidate']]
    no_energy = [c['id'] for c in cards if c['energy_keV'] is None]
    counts = acquisition['counts']
    clock = coarse['clock']
    require(len(cards)==len(set(ids))==counts['qualified_triggers']==spectra['original']['triggers']
            and len(candidates)==observed['summary']['candidates']
            and len(no_energy)==counts['triggers_without_energy']
            and sum(coarse['observed_counts'][:2])==len(cards)
            and sum(coarse['observed_counts'])==clock['parent_count']
            and acquisition['live_time_ns']==observed['live_time_ns']>=clock['last_birth_s']*1e9
            and math.isclose(clock['mle_Bq'],clock['parent_count']/clock['last_birth_s'])
            and all(c[k]==e[k] for c,e in zip(cards,events['events'],strict=True)
                    for k in ('id','candidate','energy_keV')),
            'Keep the complete trigger and parent denominators and the original last birth.')
    subsets = [conditional['selected_original_trigger_ids'],pulses['original_ids']]
    require(all(set(ids).issubset(candidates) for ids in subsets)
            and not conditional['summary']['ranked'] and conditional['summary']['source_position_mm'] is None
            and len(coarse['finite_positions'])>1 and any(c['radius']=='wrong_for_all' for c in validation['cases'])
            and any(r['all_paths']['parallel'] for r in bands['rays']),
            'These observations no longer match the recorded unresolved acquisition.')
    best_residuals = {}
    for tid in pulses['original_ids']:
        values = [row['group_rms'] for row in pulses['paths'] if row['id']==tid and row['group_rms'] is not None]
        best_residuals[str(tid)] = min(values,default=None)
    attempts = []
    for item in conditional['alternatives']:
        s = item['summary']
        attempts.append(dict(source_mm=item['source']['source_mm'],status=s['status'],
                             numerator_ess=s['numerator_ess'],selection_ess=s['selection_ess'],
                             unknown_native_parents=s['unknown_native_parents']))
    holdout = [{k:c[k] for k in ('case_id','configured','maximizers','radius','position','side','continuous_status')}
               for c in validation['cases']]
    limiting = dict(position_mm=None,distance_mm=None,distance_interval_mm=None,activity_Bq=None)
    return dict(status='position_unavailable',trigger_ids=ids,candidate_ids=candidates,
                without_energy_ids=no_energy,live_time_ns=observed['live_time_ns'],total_activity=clock,
                sources={key:dict(limiting) for key in ('Cs137','Co60')},
                positions_mm=coarse['positions_mm'],finite_positions=coarse['finite_positions'],
                isolated=dict(completions=len(coarse['fits']),maximizers=coarse['maximizers'],
                              missing=len(coarse['missing']),profiles=coarse['summary']),
                spectral={k:dict(rates_Bq=v['rates_Bq'],closest=v['closest'])
                          for k,v in spectra['assignments'].items()},
                conditional=dict(ids=subsets[0],attempts=attempts),
                geometry=dict(ids=subsets[1],min_group_rms=best_residuals,
                              rays=[dict(unit=r['unit'],domain_mm=r['domain_mm'],**{
                                  k:r['all_paths'][k] for k in ('common_mm','full_open_domain','parallel')})
                                    for r in bands['rays']]),
                holdout=holdout,
                reasons=['Unknown native support and concentrated conditional weights prevent a source ranking.',
                         'Geometrically compatible paths include parallel incidence.',
                         'Finite calibration leaves competing positions. The isolated surrogate missed distances on held-out data.'],
                scope='The last birth constrains total activity under the simulated count-stop law. '
                      'The separate models condition on different observations. Their scores cannot be pooled. '
                      'A configured source coordinate or activity is not a measurement.')


def create(declaration,folder):
    require(folder.is_relative_to(ROOT/'.local'),'Keep source studies local.')
    def ref(path):
        return dict(ref=path.relative_to(ROOT).as_posix(),sha256=sha(path))
    cfg = local(ref(declaration))
    require(sha(safe_path(ROOT,cfg['archive']['ref']))==cfg['archive']['sha256'],'Keep the original trigger archive.')
    result = assemble(cfg)
    out = folder/'COMPLETE.json'
    preserve(out,dict(kind=KIND,declaration=ref(declaration),producer_sha256=sha(__file__),outcome=result))
    name = folder.name
    points = [dict(id=k,source_mm=v) for k,v in result['positions_mm'].items()]
    study = dict(kind='gegi_source_study_v1',title='Single-view source position and activity',
                 acquisition=dict(run_name=name,report=cfg['acquisition'],candidate_archive=cfg['archive'],
                                  selected_original_trigger_ids=result['candidate_ids']),
                 source_model='finite_whole_parent_mixed_count_stop',source_points=points,
                 artifacts=[dict(role='single_acquisition_outcome',kind=KIND,
                                 title='Single-view evidence and limitations',**ref(out))],
                 stages=[],scope=result['scope'])
    preserve(folder/'study.json',study)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--declaration',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    create(args.declaration.resolve(),args.output.resolve())
