"""Control jobs for prepared source studies, reusing saved scientific stages."""
from __future__ import annotations

import argparse
import copy
from contextlib import closing
import json
import math
import os
from pathlib import Path
import re
import sys
import threading

import gegi_study_artifacts as artifacts
import gegi_candidate_storage as storage
from local_ui_jobs import run_command, safe_path
import scenario_workflow as W

KIND='local_gegi_study_control_v1'
STATE='.local/local-control-v1/gegi-study-jobs.json'
OUTPUTS='.local/gegi-source-studies'
PREPARED_INPUTS='.local/gegi-saved-inputs/source-studies'
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')
EXECUTABLE={'latent_prepare','native','full_prepare','numerator','selection','normalization','comparison',
            'source_native_prepare','source_native_fit','source_native_shapes','parent_history_diagnostic',
            'parent_arrival_fit','parent_arrival_diagnostic'}


def study_name(name):
    W.require(type(name) is str and NAME.fullmatch(name),'Use a study name of 1–48 letters, numbers, underscores or hyphens.')
    return name


class StudyControl:
    def __init__(self,workflow,*,runner=None):
        self.workflow=workflow;self.root=workflow.root;self.runner=runner or run_command
        self.path=safe_path(self.root,STATE);self.jobs={};self._running=set();self._stops={}
        if self.path.is_file():
            saved=W.read(self.path)
            W.require(saved.get('kind')==KIND and type(saved.get('studies')) is list,'Preserve the unsupported study registry for inspection.')
            for job in saved['studies']:
                job.setdefault('archived',False)
                self.jobs[study_name(job['name'])]=job
                if job['status'] in ('running','stop_requested'):
                    if W.identity_ended(job.get('driver')):
                        job.update(status='interrupted',error='The previous session ended; resume keeps the saved configuration and completed stages.')
                    else:self.workflow._active='gegi-study-'+job['name']

    def _persist(self):
        W.write(self.path,dict(kind=KIND,studies=list(self.jobs.values())))

    def _job(self,name):
        study_name(name);W.require(name in self.jobs,'Register or select an existing source study.')
        return self.jobs[name]

    def _configuration(self,job,*,reload=False):
        path=safe_path(self.root,job['manifest_ref'])
        W.require(W.sha(path)==job['manifest_sha256'],'The registered study manifest changed. Preserve the old study and register a new configuration.')
        return artifacts.load(self.root,job['manifest_ref']) if reload else job['config']

    def options(self):
        with self.workflow._lock:
            return dict(studies=[{key:job[key] for key in ('name','status','manifest_ref')} |
                                dict(archived=job.get('archived',False),
                                     common_source=any(row.get('kind',artifacts.STAGE_KINDS.get(row.get('role')))==artifacts.INCIDENT_SOURCE for row in
                                                       job.get('config',{}).get('artifacts',[]))) for job in self.jobs.values()],
                        source_models=artifacts.source_models())

    def import_model(self,bundle_ref):
        """Install independent source-model data without starting a study."""
        from gegi_source_model_bundle import install
        with self.workflow._lock:
            self.workflow._idle()
            return install(self.root,bundle_ref)

    def compose_model(self,name,cs_profile_id,co_profile_id,photon_weights):
        """Register explicit independent-photon inputs; never start a study."""
        import gegi_study_preparation as preparation
        from gegi_photon_input_mixture import assemble
        study_name(name)
        W.require(type(photon_weights) is list and len(photon_weights)==3 and
                  all(type(value) in (int,float) and math.isfinite(value) and value>0
                      for value in photon_weights),
                  'Enter three explicit positive relative emitted-photon weights, in the displayed energy order.')
        with self.workflow._lock:
            self.workflow._idle()
            profiles=preparation.profiles(self.root)
            chosen=[]
            for profile_id,model,lines in ((cs_profile_id,'cs137_single_photon',[661.657]),
                                          (co_profile_id,'co60_single_photon',[1173.228,1332.492])):
                row=next((item for item in profiles if item['id']==profile_id),None)
                W.require(row is not None and row['status']=='available' and
                          row['source_model']==model and row['incident_lines_keV']==lines,
                          'Choose the registered exact Cs-137 and Co-60 single-photon profiles explicitly.')
                chosen.append(dict(ref=row['ref'],sha256=row['sha256']))
            lines=[dict(profile_id=source,incident_keV=energy,photon_weight=weight)
                   for source,energy,weight in zip(('cs','co','co'),(661.657,1173.228,1332.492),
                                                  photon_weights,strict=True)]
            receipt=assemble(self.root,dict(cs=chosen[0],co=chosen[1]),lines,
                             '.local/gegi-source-model-inputs/'+name)
            profile=W.read(safe_path(self.root,receipt['profile']['ref']))
            W.require(profile['source_model']=='mixed_single_photon',
                      'The assembled profile must retain the mixed single-photon model identity.')
            profile['title']=name
            profile.setdefault('provenance',{})['assembled_profile']=receipt['profile']
            profile_ref=preparation.PROFILE_ROOT+'/'+name+'.json'
            path=safe_path(self.root,profile_ref);body=W.encoded(profile)
            if path.exists():
                W.require(path.read_bytes()==body,'Preserve the existing physical profile; choose another name.')
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as stream:stream.write(body)
            return dict(status=receipt['status'],title=name,profile_ref=profile_ref,profile_id=W.sha(path),
                        incident_lines_keV=receipt['incident_lines_keV'],line_masses=receipt['line_masses'],
                        photon_weights=photon_weights,assembly_profile=receipt['profile'],calculation_started=False)

    def configuration_options(self):
        """List existing acquisition identities and explicit prepared configurations."""
        candidates=self.workflow.gegi_candidates();acquisitions=[]
        for row in candidates.options()['jobs']:
            if row['status']!='completed':continue
            directory,report,digest=candidates._report(row['name'])
            acquisitions.append(dict(name=row['name'],label=row['name'],
                run_ref=directory.relative_to(self.root).as_posix(),report_sha256=digest,
                candidate_archive_sha256=report['artifacts']['compton-candidates.sqlite']['sha256']))
        with self.workflow._lock:
            refs={job['manifest_ref']:job['name'] for job in self.jobs.values()}
        directory=safe_path(self.root,PREPARED_INPUTS)
        if directory.is_dir():
            for path in sorted(directory.glob('*.json')):
                refs.setdefault(path.relative_to(self.root).as_posix(),path.stem)
        prepared=[]
        for ref,label in refs.items():
            row=dict(manifest_ref=ref,label=label,status='unavailable',acquisition_names=[])
            try:
                path=safe_path(self.root,ref);digest=W.sha(path);config=W.read(path)
                row.update(id=W.digest(dict(manifest_ref=ref,manifest_sha256=digest)),manifest_sha256=digest)
                W.require(config.get('kind')==artifacts.KIND,'This file is not a prepared GeGI source study.')
                acquisition=config.get('acquisition',{});report_sha=acquisition.get('report',{}).get('sha256')
                archive_sha=acquisition.get('candidate_archive',{}).get('sha256')
                ids=acquisition.get('selected_original_trigger_ids',[])
                row.update(report_sha256=report_sha,candidate_archive_sha256=archive_sha,
                    original_trigger_ids=copy.deepcopy(ids),source_model=copy.deepcopy(config.get('source_model',acquisition.get('source_model'))),
                    source_points=copy.deepcopy(config.get('source_points',[])),stages=copy.deepcopy(config.get('stages',[])))
                row['acquisition_names']=[item['name'] for item in acquisitions
                    if item['report_sha256']==report_sha and item['candidate_archive_sha256']==archive_sha]
                W.require(ids and row['source_model'] is not None and row['source_points'] and
                          (row['stages'] or config.get('artifacts')),
                          'Prepared input needs the full original-ID group, source model, source points and saved artifacts or declared stages.')
                W.require(row['acquisition_names'],'No completed acquisition matches this prepared report and archive identity.')
                row['status']='available'
            except (OSError,ValueError,W.ControlError) as error:
                row['reason']=str(error)
            prepared.append(row)
        return dict(acquisitions=acquisitions,prepared_inputs=prepared,
                    prepared_input_directory=PREPARED_INPUTS,source_models=artifacts.source_models())

    def mix_saved(self,name,source_study,photon_weights):
        """Mix bound saved component laws; retain every original ID and unknown."""
        import gegi_mixed_source_likelihood as mixture
        study_name(name)
        W.require(type(photon_weights) is list and all(type(row) is dict and
                  set(row)=={'source_id','photon_weight'} and type(row['source_id']) is str and
                  type(row['photon_weight']) in (int,float) and math.isfinite(row['photon_weight']) and
                  row['photon_weight']>0 for row in photon_weights),
                  'Enter an explicit positive relative emitted-photon weight for every declared source point.')
        with self.workflow._lock:
            original=self._job(source_study)
            W.require(name!=source_study,'Give the derived mixture a new name to preserve its original study.')
            config=self._configuration(original);points=config['source_points'];ids=config['original_trigger_ids']
            weights={row['source_id']:row['photon_weight'] for row in photon_weights}
            W.require(points and len(weights)==len(photon_weights)==len(points) and
                      set(weights)=={str(row['id']) for row in points},
                      'Submit one explicit positive photon weight for each source point in this study.')
            view=artifacts.results(self.root,config)
            comparison=view.get('source_comparison') or {}
            references=comparison.get('input_diagnostics')
            if references is None:
                references=[]
                for case in config.get('candidate_sources',[]):
                    if case.get('status') in ('unsupported','unknown') or not case.get('diagnostic_ref'):
                        continue
                    path=safe_path(self.root,case['diagnostic_ref'])
                    if path.is_file():
                        references.append(dict(ref=case['diagnostic_ref'],sha256=W.sha(path),
                            source_id=str(case['source_id']),original_trigger_id=case['original_trigger_id']))
            indexed={}
            for row in references:
                key=(str(row['source_id']),row['original_trigger_id'])
                W.require(key[0] in weights and key[1] in ids and key not in indexed,
                          'Saved diagnostics must retain one binding per declared source point and original ID.')
                indexed[key]=dict(ref=row['ref'],sha256=row['sha256'])
            declaration={'kind':mixture.DECLARATION_KIND,'weight_measure':mixture.WEIGHT_MEASURE,
                'selected_original_trigger_ids':copy.deepcopy(ids),
                'source_study':dict(ref=original['manifest_ref'],sha256=original['manifest_sha256']),
                'acquisition':copy.deepcopy(config['acquisition']),'source_points':copy.deepcopy(points),
                'components':[dict(id=str(point['id']),source_id=str(point['id']),
                    source_mm=copy.deepcopy(point['source_mm']),photon_weight=weights[str(point['id'])],
                    diagnostics={str(tid):indexed[str(point['id']),tid] for tid in ids
                                 if (str(point['id']),tid) in indexed}) for point in points]}
            result=mixture.summarize(self.root,declaration)
            base=OUTPUTS+'/'+name
            documents=[(base+'/declaration.json',declaration)]
            for ref,document in documents:
                path=safe_path(self.root,ref);body=W.encoded(document)
                if path.exists():W.require(path.read_bytes()==body,'Preserve the existing mixture declaration; choose another name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(body)
            result['declaration']=dict(ref=base+'/declaration.json',sha256=W.sha(safe_path(self.root,base+'/declaration.json')))
            result_ref=base+'/result.json';path=safe_path(self.root,result_ref);body=W.encoded(result)
            if path.exists():W.require(path.read_bytes()==body,'Preserve the existing mixture result; choose another name.')
            else:
                with path.open('xb') as stream:stream.write(body)
            manifest={'kind':artifacts.KIND,'title':name,'acquisition':copy.deepcopy(config['acquisition']),
                'source_model':copy.deepcopy(config.get('source_model')),'source_points':copy.deepcopy(points),
                'derived_from':declaration['source_study'],'stages':[],
                'artifacts':[dict(key='spatial-photon-mixture',role='spatial_photon_mixture',
                    title='Saved spatial single-photon mixture',kind=mixture.KIND,ref=result_ref,sha256=W.sha(path))]}
            manifest_ref=base+'/study.json';path=safe_path(self.root,manifest_ref);body=W.encoded(manifest)
            if path.exists():W.require(path.read_bytes()==body,'Preserve the existing derived study; choose another name.')
            else:
                with path.open('xb') as stream:stream.write(body)
            return self.register(name,manifest_ref)

    def incident_source(self,name,source_study):
        """Explicitly derive common-source evidence from one registered period sum."""
        import gegi_incident_source as source
        study_name(name)
        with self.workflow._lock:
            original=self._job(source_study)
            W.require(name!=source_study and self.root==W.ROOT,'Use a separate study name in this project.')
            config=self._configuration(original)
            view=artifacts.results(self.root,config)
            phases={}
            for row in view['artifacts']:
                if row['binding_status']!='bound':continue
                if row['kind']==artifacts.INCIDENT_PHASE:
                    item={k:row[k] for k in ('ref','sha256')}
                elif row['kind']==artifacts.INCIDENT_SITE_FIT:
                    item=row['summary']['phase_result']
                else:continue
                phases[item['ref'],item['sha256']]=item
            W.require(len(phases)==1,'Choose a study bound to one original period-summed incidence result.')
            phase,=phases.values()
            base=OUTPUTS+'/'+name
            manifest_ref=base+'/study.json'
            manifest_path=safe_path(self.root,manifest_ref)
            previous=self.jobs.get(name)
            parent=dict(ref=original['manifest_ref'],sha256=original['manifest_sha256'])
            W.require(previous is None or previous['manifest_ref']==manifest_ref,
                      'This study name already belongs to another saved configuration.')
            if manifest_path.exists():
                saved=W.read(manifest_path)
                records=saved.get('artifacts',[])
                W.require(saved.get('derived_from')==parent and len(records)==1 and records[0].get('kind')==source.KIND
                          and W.read(artifacts._bound(self.root,records[0]))['inputs']['phase_result']==phase,
                          'Preserve the other saved study and choose a distinct result name.')
                return self.register(name,manifest_ref)
            output=safe_path(self.root,base+'/common-source.json')
            result=source.run(artifacts._bound(self.root,phase),output)
            manifest=dict(kind=artifacts.KIND,title=name,derived_from=parent,
                acquisition=copy.deepcopy(config['acquisition']),source_model=config['source_model'],
                source_points=copy.deepcopy(config['source_points']),stages=[],
                artifacts=[dict(key='common-source',role='measured_incident_common_source',
                    title='Common-source hypotheses and paired errors',kind=source.KIND,**result['result'])])
            W.write(manifest_path,manifest,fresh=True)
            return self.register(name,manifest_ref)

    def finite_source(self,name,source_study,independent_study,conditioned_prior):
        """Use registered common-source studies only. Never choose a prior or a second run."""
        import gegi_incident_finite_source as source
        study_name(name)
        with self.workflow._lock:
            W.require(self.root==W.ROOT and len({name,source_study,independent_study})==3,
                      'Use separate names for the primary study, numerical check and saved result.')
            def evidence(job):
                config=self._configuration(job)
                records=[r for r in config['artifacts'] if r.get('kind',artifacts.STAGE_KINDS.get(r.get('role')))==artifacts.INCIDENT_SOURCE]
                W.require(len(records)==1,'Select a study with one saved common-source analysis.')
                item={k:records[0][k] for k in ('ref','sha256')}
                result=W.read(artifacts._bound(self.root,item))
                W.require(result['kind']==artifacts.INCIDENT_SOURCE and
                          artifacts._incident_source_identity(self.root,config,result,artifacts._reader(self.root))=='bound',
                          'The common-source result must match its registered acquisition and support.')
                return config,item
            original=self._job(source_study)
            config,primary=evidence(original)
            check=evidence(self._job(independent_study))[1] if independent_study is not None else None
            source._prior(conditioned_prior,config['source_points'])
            declaration=dict(kind=source.KIND+'_declaration',primary=primary,
                             independent_check=check,conditioned_prior=conditioned_prior)
            base=OUTPUTS+'/'+name
            manifest_ref=base+'/study.json'
            path=safe_path(self.root,manifest_ref)
            parent=dict(ref=original['manifest_ref'],sha256=original['manifest_sha256'])
            previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,
                      'Choose a new analysis name. Another saved configuration uses this one.')
            if path.exists():
                saved=W.read(path)
                rows=saved.get('artifacts',[])
                W.require(saved.get('derived_from')==parent and len(rows)==1 and rows[0].get('kind')==source.KIND,
                          'Keep the other analysis and choose a different name.')
                result=W.read(artifacts._bound(self.root,rows[0]))
                W.require(W.read(artifacts._bound(self.root,result['declaration']))==declaration,
                          'Use a new name for a different prior or numerical check.')
                return self.register(name,manifest_ref)
            spec=safe_path(self.root,base+'/declaration.json')
            if spec.exists():
                W.require(W.read(spec)==declaration,'Keep the previous declaration and choose another name.')
            else:
                W.write(spec,declaration,fresh=True)
            binding=dict(ref=base+'/declaration.json',sha256=W.sha(spec))
            output=source.run(self.root,binding,safe_path(self.root,base+'/finite-source.json'))
            manifest=dict(kind=artifacts.KIND,title=name,derived_from=parent,
                acquisition=copy.deepcopy(config['acquisition']),source_model=config['source_model'],
                source_points=copy.deepcopy(config['source_points']),stages=[],
                artifacts=[dict(key='finite-source',role='measured_incident_finite_source',
                    title='Conditional position, distance and discrete credible sets',kind=source.KIND,**output)])
            W.write(path,manifest,fresh=True)
            return self.register(name,manifest_ref)

    def independent_saved(self,name,source_study,model_kind):
        """Save an explicitly chosen isolated-photon conditional model, without a worker."""
        import gegi_independent_event_likelihood as likelihood
        import gegi_event_observation_partition as partition
        study_name(name)
        W.require(model_kind==likelihood.MODEL_KIND,
                  'Explicitly choose the isolated independent single-photon event model.')
        with self.workflow._lock:
            original=self._job(source_study)
            W.require(name!=source_study,'Give the derived conditional analysis a new name.')
            config=self._configuration(original)
            view=artifacts.results(self.root,config)
            mixtures=[row for row in view['artifacts'] if row['kind']==artifacts.SPATIAL_MIXTURE
                      and row['binding_status']=='bound']
            W.require(len(mixtures)==1,'Choose a saved study with one bound spatial single-photon mixture result.')
            mixture_binding={key:mixtures[0][key] for key in ('ref','sha256')}
            mixture_path=safe_path(self.root,mixture_binding['ref'])
            W.require(W.sha(mixture_path)==mixture_binding['sha256'],'The saved per-event mixture changed.')
            mixture=W.read(mixture_path)
            supports=[component['complete_component_target']['onset_support_ns']
                      for event in mixture['events'] for component in event.get('components',[])]
            W.require(supports and all(value==supports[0] for value in supports),
                      'The saved mixture needs one available, consistent onset contract before its original ADC windows can be partitioned.')
            ids=config['original_trigger_ids']
            W.require(mixture['selected_original_trigger_ids']==ids,'Keep the complete original-ID group.')
            base=OUTPUTS+'/'+name
            manifest_ref=base+'/study.json'
            previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,
                      'This analysis name already belongs to another saved configuration.')
            def save(ref,value):
                path=safe_path(self.root,ref);body=W.encoded(value)
                if path.exists():W.require(path.read_bytes()==body,'Preserve the existing conditional analysis; choose another name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(body)
                return dict(ref=ref,sha256=W.sha(path))
            observation=partition.inspect_observations(self.root,config['acquisition']['candidate_archive'],ids,
                                                       onset_support_ns=supports[0])
            partition_binding=save(base+'/observation-partition.json',observation)
            declaration={'kind':likelihood.DECLARATION_KIND,'model_kind':model_kind,
                'per_event_mixture':mixture_binding,'observation_partition':partition_binding,
                'source_study':dict(ref=original['manifest_ref'],sha256=original['manifest_sha256']),
                'acquisition':copy.deepcopy(config['acquisition']),'source_points':copy.deepcopy(config['source_points'])}
            result=likelihood.summarize(self.root,declaration)
            result['declaration']=save(base+'/declaration.json',declaration)
            result_binding=save(base+'/result.json',result)
            manifest={'kind':artifacts.KIND,'title':name,'acquisition':copy.deepcopy(config['acquisition']),
                'source_model':copy.deepcopy(config.get('source_model')),'source_points':copy.deepcopy(config['source_points']),
                'derived_from':declaration['source_study'],'stages':[],
                'artifacts':[dict(key='independent-isolated-events',role='independent_event_likelihood',
                    title='Isolated independent single-photon conditional model',kind=likelihood.KIND,**result_binding)]}
            save(manifest_ref,manifest)
            return self.register(name,manifest_ref)

    def _position_catalog(self,name,*,pairs_only=False):
        """List only registered results on the same acquisition. Resolve submitted choices again on save."""
        source=self._job(name)
        base=self._configuration(source)
        W.require(not source.get('archived') and base.get('source_model')==artifacts.POPULATION_IMPORTANCE_MODEL,
                  'Open an active shared-population study.')
        profiles=(artifacts.POPULATION_ACTIVITY_PROFILE,artifacts.POPULATION_ZERO_MARGINAL,artifacts.POPULATION_RATE_SELECTION)
        allowed=(*profiles,artifacts.POPULATION_IMPORTANCE_INTEGRAL,artifacts.POPULATION_SELECTION_REFINEMENT,
                 artifacts.POPULATION_PROJECTED_NOISE,artifacts.PAIRED_LOG_MOMENTS,artifacts.POPULATION_OBSERVED_CELL)
        choices={};admissions={};unavailable=[];rates={};selections={}
        archive=base['acquisition']['candidate_archive'];ids=base['original_trigger_ids']
        headers={}
        def header(item):
            key=item['ref'],item['sha256']
            if key not in headers:
                saved=artifacts._document(artifacts._bound(self.root,item))
                kind=saved['kind']
                h=artifacts._pick(saved,('kind','archive','selected_original_trigger_ids','observation',
                                         'source_refinement','observed_cell'))
                if not pairs_only and kind in allowed and kind!=artifacts.POPULATION_OBSERVED_CELL:
                    h['nuclei']={f['family_id']:f['source_id'] for f in saved['source_families']
                                 if f['family_kind']=='new_parent' and 'activity_Bq' in f['specification']}
                    if kind in profiles:
                        h['points']=artifacts.population_rate_support(saved)
                        if 'background_marginal' in saved:
                            mix=saved['background_marginal']
                            h['background_marginal']=dict(prior=mix['prior'],points=[
                                artifacts._pick(p,('id','component_ids')) for p in mix['points']])
                headers[key]=h
            return headers[key]
        for job in self.jobs.values():
            cfg=job['config']
            if (job.get('archived') or cfg.get('source_model')!=artifacts.POPULATION_IMPORTANCE_MODEL
                or cfg.get('original_trigger_ids')!=ids or cfg['acquisition'].get('candidate_archive')!=archive):
                continue
            try:
                cfg=base if job is source else self._configuration(job)
                for row in cfg['artifacts']:
                    kind=row.get('kind') or artifacts.STAGE_KINDS.get(row.get('role'))
                    if not row.get('sha256') or (kind and kind not in allowed):
                        continue
                    if pairs_only and kind and kind!=artifacts.PAIRED_LOG_MOMENTS and (
                            job is not source or kind not in profiles[:2]):
                        continue
                    item={k:row[k] for k in ('ref','sha256')}
                    saved=header(item)
                    if saved['kind'] not in allowed:
                        continue
                    W.require(saved['archive']==archive and saved['selected_original_trigger_ids']==ids,
                              'The saved result belongs to another group.')
                    observation=saved['observation']
                    if saved['kind']==artifacts.PAIRED_LOG_MOMENTS:
                        selections[W.digest(item)]=(item,saved['source_refinement'],job['name'])
                    if job['name']==name and saved['kind'] in (artifacts.POPULATION_ACTIVITY_PROFILE,artifacts.POPULATION_ZERO_MARGINAL):
                        label='Physical zeros integrated' if saved['kind']==artifacts.POPULATION_ZERO_MARGINAL else 'All parent marks'
                        rates[W.digest(item)]=(item,saved['source_refinement'],label)
                    if pairs_only:
                        continue
                    admitted=item if saved['kind']==artifacts.POPULATION_OBSERVED_CELL else saved.get('observed_cell')
                    if admitted:
                        admissions[W.digest(admitted)]=dict(study=job['name'],binding=admitted,observation=observation)
                    if saved['kind']==artifacts.POPULATION_OBSERVED_CELL:
                        continue
                    slots=[({},'')]
                    if saved['kind'] in profiles:
                        slots=[(dict(rate_point_id=p['id']),' · '+p['id']) for p in saved['points']]
                        slots.extend((dict(background_marginal_id=p['id']),' · integrated background · '+p['id'])
                                     for p in saved.get('background_marginal',{}).get('points',[]))
                        slots.append((dict(integrate_rates=True),' · integrate the full rate grid'))
                    for selector,suffix in slots:
                        binding=dict(result=item,**selector)
                        choices[W.digest(binding)]=dict(study=job['name'],title=job['name']+suffix,
                            observation=observation,binding=binding,points=cfg['source_points'],nuclei=saved['nuclei'],
                            rate_support=saved['points'] if selector.get('integrate_rates') else None,
                            background=saved.get('background_marginal'))
            except (OSError,ValueError,W.ControlError,KeyError) as exc:
                unavailable.append(dict(study=job['name'],reason=str(exc)))
        pairs={}
        for item,source_refinement,label in rates.values():
            for selected,factors,study in selections.values():
                if factors==source_refinement:
                    pair=dict(rate_profile=item,stable_selection=selected)
                    pairs[W.digest(pair)]=dict(spec=pair,title=label+' · '+study+' · '+selected['sha256'][:10])
        return base,choices,admissions,unavailable,pairs

    def population_position_options(self,name):
        with self.workflow._lock:
            base,choices,admissions,unavailable,pairs=self._position_catalog(name)
            return dict(families=[p['id'] for p in base['source_points']],unavailable=unavailable,
                rate_selections=[dict(key=k,title=p['title']) for k,p in pairs.items()],
                choices=[dict(key=k,title=c['title'],points=c['points'],nuclei=c['nuclei'],observation=c['observation']['sha256'],
                              rate_support=c['rate_support'],fixed_photon_prior=c['background'] is not None)
                         for k,c in choices.items()],
                admissions=[dict(key=k,title=c['study'],observation=c['observation']['sha256']) for k,c in admissions.items()])

    def population_position(self,name,source_study,family_id,positions,anchor_admission,conditioned_prior,
                            numerical_coupling='disjoint',joint_rate_masses=None,library_sampling_law=None,
                            co_located_sources=None,deposit_coincidences=False,readout_timing=False,known_position=None):
        import gegi_population_position as position
        study_name(name)
        with self.workflow._lock:
            W.require(self.root==W.ROOT and source_study!=name,'Use a new joint position study name in this project.')
            config,choices,admissions,_,_=self._position_catalog(source_study)
            group=artifacts.moving_families(family_id,[] if co_located_sources is None else co_located_sources)
            W.require(set(group)<={r['id'] for r in config['source_points']} and positions
                      and numerical_coupling in ('disjoint','paired_by_population'),
                      'Choose the designated family and its alternative positions.')
            rows=[];observations=[];joint=None
            for p in positions:
                W.require(type(p) is dict and set(p)=={'id','source_mm','primary','independent_check'}
                          and type(p['id']) is str and p['id'].strip() and type(p['source_mm']) is list
                          and len(p['source_mm'])==3 and all(type(x) in (int,float) and math.isfinite(x) for x in p['source_mm']),
                          'Name each position and retain its finite XYZ coordinate in world mm.')
                row=dict(id=p['id'],source_mm=p['source_mm'])
                for lane in position.LANES:
                    token=p[lane]
                    if token is None:
                        row[lane]=dict(unavailable_reason='No saved '+lane.replace('_',' ')+' supplied for this position.')
                        continue
                    W.require(type(token) is str and token in choices,'Choose an unchanged registered population result.')
                    choice=choices[token]
                    support=choice['rate_support']
                    W.require((support is None)==(joint_rate_masses is None),
                              'Use the shared rate prior across all available positions and both integration runs.')
                    if support is not None:
                        W.require(type(joint_rate_masses) is list and len(joint_rate_masses)>=len(support)
                                  and all(type(m) is dict and set(m)=={'id','mass'} and m['id']==r['id']
                                          for m,r in zip(joint_rate_masses,support)),
                                  'Enter one prior mass for each rate vector in the original order.')
                        components=[dict(r,mass=m['mass']) for r,m in zip(support,joint_rate_masses)]
                        by_id={r['id']:r for r in support}
                        for m in joint_rate_masses[len(support):]:
                            W.require(set(m)=={'id','mass','base_rate_id','inactive_sources'} and m['base_rate_id'] in by_id,
                                      'Select an original rate vector for each zero-activity alternative.')
                            point=artifacts.inactive_rate_vector(by_id[m['base_rate_id']],m['id'],m['inactive_sources'])
                            components.append(dict(point,mass=m['mass']))
                        proposed=dict(kind='common_joint_rate_prior_before_anchor_selection',
                                      components=components)
                        W.require(joint is None or joint==proposed,'Match the actual physical rates and masses at every position.')
                        joint=proposed
                        artifacts._joint_rate_law(joint,support,choice['background'],
                                                  moving=() if known_position is not None else group)
                    here={point['id'] for point in choice['points'] if point['source_mm']==p['source_mm']}
                    W.require(set(group)<=here and (len(group)==1 or all(
                              k in choice['nuclei'] and isotope in (None,choice['nuclei'][k])
                              for k,isotope in group.items())),
                              'Select a saved result with all designated parents at this position.')
                    observations.append(choice['observation'])
                    row[lane]=choice['binding']
                rows.append(row)
            W.require(observations and all(o==observations[0] for o in observations)
                      and len(set(p['id'] for p in rows))==len(rows)==len({tuple(p['source_mm']) for p in rows}),
                      'Use distinct alternatives on one identical saved observation.')
            W.require(anchor_admission is None or (anchor_admission in admissions and
                      admissions[anchor_admission]['observation']==observations[0]),'Use the same observed-union admission.')
            admission=None if anchor_admission is None else admissions[anchor_admission]['binding']
            position.finite._prior(conditioned_prior,rows,kind=position.PRIOR)
            spec=dict(kind=position.KIND+'_declaration',family_id=family_id,observation=observations[0],numerical_coupling=numerical_coupling,
                      positions=rows,anchor_admission=admission,conditioned_prior=conditioned_prior)
            if co_located_sources:
                spec['co_located_sources']=co_located_sources
            if deposit_coincidences:
                spec['deposit_coincidences']=deposit_coincidences
            if readout_timing:
                spec['readout_timing']=readout_timing
            if joint is not None:
                spec['joint_rate_prior']=joint
            if known_position is not None:
                spec['known_position']=known_position
                artifacts.population_known_position(spec)
            if library_sampling_law is not None:
                W.require(library_sampling_law==position.library.LAW,'Declare independent complete uniform library histories.')
                spec['library_sampling_law']=library_sampling_law
            return self._derived_population(name,config,spec,'position.json',position.run)

    def population_rate_selection(self,name,source_study,pair):
        import gegi_population_rate_selection as rates
        study_name(name)
        with self.workflow._lock:
            W.require(self.root==W.ROOT and source_study!=name,'Choose a distinct saved study name.')
            config,_,_,_,pairs=self._position_catalog(source_study,pairs_only=True)
            W.require(pair in pairs,'Use an unchanged registered rate profile and stable selection on the same original populations.')
            spec=dict(kind=rates.KIND+'_declaration',**pairs[pair]['spec'])
            return self._derived_population(name,config,spec,'projected-rates.json',rates.run)

    def _derived_population(self,name,config,spec,filename,run):
        base=OUTPUTS+'/'+name
        manifest=base+'/study.json'
        declaration=safe_path(self.root,base+'/declaration.json')
        output=safe_path(self.root,base+'/'+filename)
        path=safe_path(self.root,manifest)
        parent=dict(ref=config['manifest_ref'],sha256=config['manifest_sha256'])
        previous=self.jobs.get(name)
        W.require(previous is None or previous['manifest_ref']==manifest,'Use another study name.')
        if declaration.exists():
            W.require(W.read(declaration)==spec,'Preserve the existing declaration and use a new study name.')
        else:
            W.require(not path.exists() and not output.exists(),'Keep the existing study files unchanged.')
            W.write(declaration,spec,fresh=True)
        item=dict(ref=base+'/declaration.json',sha256=W.sha(declaration))
        if path.exists():
            W.require(output.exists() and W.read(path).get('derived_from')==parent,
                      'Preserve the registered population study and its existing result.')
        run(self.root,item,output,study=path,title=name,parent=parent)
        return self.register(name,manifest)

    def mixed_rates(self,name,source_study,source_sha256,activity_grid,background_prior=None):
        """Profile a separately declared rate grid on one already mixed, registered population."""
        import gegi_population_activity_profile as profile
        study_name(name)
        with self.workflow._lock:
            original=self._job(source_study)
            W.require(name!=source_study and not original.get('archived') and self.root==W.ROOT,
                      'Choose an active saved study and a separate result name.')
            config=self._configuration(original)
            matches=[r for r in artifacts.results(self.root,config)['artifacts']
                     if r['kind']==artifacts.POPULATION_SELECTION_REFINEMENT and r['binding_status']=='bound']
            W.require(len(matches)==1 and matches[0]['sha256']==source_sha256,
                      'Reopen the registered mixed population and use its original weighted selection.')
            row=matches[0]
            saved=row['summary']
            origins=[r for r in saved['source_families'] if r['family_kind']=='new_parent']
            nuclei=[r['family_id'] for r in origins if r['source_id']!='gegi_mono_gamma_v1']
            photons=[r['family_id'] for r in origins if r['source_id']=='gegi_mono_gamma_v1']
            W.require(photons,'The saved population has no external emissions. Keep its physical target unchanged.')
            profile.validate_grid(activity_grid,nuclei,photons,background_prior)
            spec=dict(kind=profile.DECLARATION_KIND,source_refinement=dict(ref=row['ref'],sha256=row['sha256']),
                      target_population=saved['target_population'],selected_original_trigger_ids=saved['selected_original_trigger_ids'],
                      activity_grid=activity_grid)
            if background_prior is not None:
                spec['background_prior']=background_prior
            base=OUTPUTS+'/'+name
            ref=base+'/study.json'
            parent=dict(ref=original['manifest_ref'],sha256=original['manifest_sha256'])
            previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==ref,'Choose a distinct name for the rate profile.')
            manifest=safe_path(self.root,ref)
            declaration=safe_path(self.root,base+'/declaration.json')
            output=safe_path(self.root,base+'/rates.json')
            if manifest.exists():
                document=W.read(manifest)
                records=document.get('artifacts',[])
                W.require(document.get('derived_from')==parent and len(records)==1 and records[0]['kind']==profile.KIND
                          and W.read(artifacts._bound(self.root,W.read(artifacts._bound(self.root,records[0]))['declaration']))==spec,
                          'This name belongs to another saved analysis.')
                return self.register(name,ref)
            if declaration.exists():
                W.require(W.read(declaration)==spec,'Use a new name for a different grid or population.')
            else:
                W.write(declaration,spec,fresh=True)
            if output.exists():
                saved_result=W.read(output)
                W.require(saved_result['kind']==profile.KIND and saved_result['declaration']==profile.refinement.binding(self.root,declaration)
                          and artifacts._identity(self.root,config,saved_result,output,artifacts._reader(self.root))=='bound',
                          'Preserve the earlier rate profile and use a different name.')
                result=profile.refinement.binding(self.root,output)
            else:
                result=profile.write_profile(self.root,declaration,output)['result']
            W.write(manifest,dict(kind=artifacts.KIND,title=name,derived_from=parent,
                    acquisition=copy.deepcopy(config['acquisition']),source_model=config['source_model'],
                    source_points=copy.deepcopy(config['source_points']),stages=[],
                    artifacts=[dict(key='mixed-rates',role='population_activity_profile',kind=profile.KIND,
                                    title='Joint nuclear activities and external photon rates',**result)]),fresh=True)
            return self.register(name,ref)

    def fraction_profile(self,name,source_study,component_ids,fractions):
        """Save a declared finite f grid using only bound independent-event evidence."""
        import gegi_source_fraction_profile as profile
        study_name(name)
        W.require(type(component_ids) is list and len(component_ids)==2 and
                  all(type(value) is str and value for value in component_ids) and len(set(component_ids))==2 and
                  type(fractions) is list and len(fractions)>=2 and
                  all(type(value) in (int,float) and math.isfinite(value) and 0<=value<=1 for value in fractions) and
                  all(a<b for a,b in zip(fractions,fractions[1:])) and fractions[0]==0 and fractions[-1]==1,
                  'Choose two distinct ordered components and a strictly increasing explicit f grid including exact 0 and 1.')
        with self.workflow._lock:
            original=self._job(source_study)
            W.require(name!=source_study,'Give the finite-grid profile a new analysis name.')
            config=self._configuration(original);view=artifacts.results(self.root,config)
            saved=[row for row in view['artifacts'] if row['kind']==artifacts.INDEPENDENT_EVENTS and row['binding_status']=='bound']
            W.require(len(saved)==1,'Choose a saved study with one bound isolated independent single-photon model.')
            joint_binding={key:saved[0][key] for key in ('ref','sha256')}
            declaration={'kind':profile.DECLARATION_KIND,'model_kind':profile.MODEL_KIND,
                'independent_event_likelihood':joint_binding,'component_ids':copy.deepcopy(component_ids),
                'photon_fraction_grid':copy.deepcopy(fractions),
                'selected_original_trigger_ids':copy.deepcopy(config['original_trigger_ids']),
                'source_study':dict(ref=original['manifest_ref'],sha256=original['manifest_sha256']),
                'acquisition':copy.deepcopy(config['acquisition']),'source_points':copy.deepcopy(config['source_points'])}
            result=profile.summarize(self.root,declaration)
            W.require(result['selected_original_trigger_ids']==config['original_trigger_ids'],
                      'The full fraction profile must retain the complete original selected-ID group.')
            base=OUTPUTS+'/'+name;manifest_ref=base+'/study.json';previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,
                      'This analysis name already belongs to another saved configuration.')
            def save(ref,value):
                path=safe_path(self.root,ref);body=W.encoded(value)
                if path.exists():W.require(path.read_bytes()==body,'Preserve the existing fraction profile; choose another name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(body)
                return dict(ref=ref,sha256=W.sha(path))
            result['declaration']=save(base+'/declaration.json',declaration)
            result_binding=save(base+'/result.json',result)
            manifest={'kind':artifacts.KIND,'title':name,'acquisition':copy.deepcopy(config['acquisition']),
                'source_model':copy.deepcopy(config.get('source_model')),'source_points':copy.deepcopy(config['source_points']),
                'derived_from':declaration['source_study'],'stages':[],
                'artifacts':[dict(key='two-source-fraction-profile',role='photon_fraction_profile',
                    title='Two-source emitted-photon fraction grid',kind=profile.KIND,**result_binding)]}
            save(manifest_ref,manifest)
            return self.register(name,manifest_ref)

    def background_case_options(self,name):
        """List explicit registered case bindings; never inspect raw native stores."""
        with self.workflow._lock:
            original=self._job(name);config=self._configuration(original);cases={}
            def add(job,source_config,binding,input_kind,tid,source_mm,source_id=None):
                key=W.digest(dict(input_kind=input_kind,result=binding))
                study=dict(ref=job['manifest_ref'],sha256=job['manifest_sha256'])
                if key in cases:
                    if study not in cases[key]['source_studies']:cases[key]['source_studies'].append(study)
                    if job['name'] not in cases[key]['study_names']:cases[key]['study_names'].append(job['name'])
                    return
                source_ids=[str(point['id']) for point in source_config['source_points'] if point['source_mm']==source_mm]
                cases[key]=dict(id=key,input_kind=input_kind,result=copy.deepcopy(binding),
                    original_trigger_id=tid,source_mm=copy.deepcopy(source_mm),
                    source_ids=[str(source_id)] if source_id is not None else source_ids,
                    source_studies=[study],study_names=[job['name']])
            for job in self.jobs.values():
                saved=job['config']
                if saved['acquisition']!=config['acquisition'] or saved['original_trigger_ids']!=config['original_trigger_ids']:
                    continue
                saved=self._configuration(job);view=artifacts.results(self.root,saved)
                for artifact in view['artifacts']:
                    if artifact['kind']==artifacts.KNOWN_HISTORY_PAIR and artifact['binding_status']=='bound':
                        summary=artifact['summary']
                        add(job,saved,{key:artifact[key] for key in ('ref','sha256')},'known_history_pair',
                            summary['original_trigger_id'],summary['source_mm'])
                comparison=view.get('source_comparison') or {}
                if comparison.get('kind')==artifacts.SOURCE_COMPARISON:
                    points={str(point['id']):point['source_mm'] for point in saved['source_points']}
                    for binding in comparison['input_diagnostics']:
                        add(job,saved,{key:binding[key] for key in ('ref','sha256')},
                            'legacy_zero_external_current_two_pole',binding['original_trigger_id'],
                            points[str(binding['source_id'])],binding['source_id'])
            return dict(source_study=name,source_study_binding=dict(ref=original['manifest_ref'],sha256=original['manifest_sha256']),
                acquisition=copy.deepcopy(config['acquisition']),selected_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
                cases=list(cases.values()),scope='Saved bindings only. Same-observation, source-law and state-measure compatibility is decided by the mixture calculation.')

    def background_mixture(self,name,source_study,cases):
        """Marginalize explicitly weighted saved cases without running scientific producers."""
        import gegi_background_history_mixture as mixture
        study_name(name)
        W.require(type(cases) is list and len(cases)>=2 and all(type(row) is dict and
                  set(row)=={'case_id','prior_weight'} and type(row['case_id']) is str and
                  type(row['prior_weight']) in (int,float) and math.isfinite(row['prior_weight']) and
                  row['prior_weight']>0 for row in cases) and len({row['case_id'] for row in cases})==len(cases),
                  'Select at least two distinct saved cases and enter each positive prior weight before pre-signal evidence.')
        with self.workflow._lock:
            original=self._job(source_study);config=self._configuration(original)
            W.require(name!=source_study,'Give the background mixture a new saved analysis name.')
            inventory=self.background_case_options(source_study);available={row['id']:row for row in inventory['cases']}
            W.require(all(row['case_id'] in available for row in cases),'Reload the registered saved background-case bindings before selecting them.')
            components=[];studies=[]
            for row in cases:
                item=available[row['case_id']]
                components.append(dict(id=item['id'],prior_weight=row['prior_weight'],input_kind=item['input_kind'],result=item['result']))
                for study in item['source_studies']:
                    if study not in studies:studies.append(study)
            declaration={'kind':mixture.DECLARATION_KIND,
                'weight_measure':'explicit_relative_background_prior_weights_before_pre_codes',
                'selected_original_trigger_ids':copy.deepcopy(config['original_trigger_ids']),
                'components':components,'source_study':inventory['source_study_binding'],'source_studies':studies,
                'acquisition':copy.deepcopy(config['acquisition']),'source_points':copy.deepcopy(config['source_points'])}
            result=mixture.summarize(self.root,declaration)
            W.require(result['selected_original_trigger_ids']==config['original_trigger_ids'],
                      'The background mixture must retain every original selected ID, including uncovered cases.')
            base=OUTPUTS+'/'+name;manifest_ref=base+'/study.json';previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,'This analysis name already belongs to another saved study.')
            def save(ref,value):
                path=safe_path(self.root,ref);body=W.encoded(value)
                if path.exists():W.require(path.read_bytes()==body,'Preserve the existing background mixture; choose another name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(body)
                return dict(ref=ref,sha256=W.sha(path))
            result['declaration']=save(base+'/declaration.json',declaration)
            result_binding=save(base+'/result.json',result)
            manifest={'kind':artifacts.KIND,'title':name,'acquisition':copy.deepcopy(config['acquisition']),
                'source_model':copy.deepcopy(config.get('source_model')),'source_points':copy.deepcopy(config['source_points']),
                'derived_from':declaration['source_study'],'stages':[],
                'artifacts':[dict(key='finite-background-history-mixture',role='background_history_mixture',
                    title='Finite saved background-history mixture',kind=mixture.KIND,**result_binding)]}
            save(manifest_ref,manifest)
            return self.register(name,manifest_ref)

    def parent_source_options(self,name):
        """List registered full-parent source results without traversing raw/native data."""
        with self.workflow._lock:
            original=self._job(name);config=self._configuration(original);components={}
            for job in self.jobs.values():
                saved=job['config']
                if saved['acquisition']!=config['acquisition'] or saved['original_trigger_ids']!=config['original_trigger_ids']:
                    continue
                saved=self._configuration(job);view=artifacts.results(self.root,saved)
                for artifact in view['artifacts']:
                    if artifact['kind']!=artifacts.PARENT_HISTORY or artifact['binding_status']!='bound':continue
                    value=artifact['summary'];physical=value['common_target']['physical_source']
                    library_binding=value['library'];library_path=safe_path(self.root,library_binding['ref'])
                    W.require(W.sha(library_path)==library_binding['sha256'],'A registered complete-parent library changed.')
                    library=W.read(library_path)
                    raw=library['provenance']['transport_inputs']['truth.lh5']
                    onset=value['common_target']['onset_measure'];study=dict(ref=job['manifest_ref'],sha256=job['manifest_sha256'])
                    key=W.digest(dict(source_study=study,library=library_binding,onset_measure=onset))
                    if key not in components:
                        components[key]=dict(id=key,study_name=job['name'],source_study=study,library=library_binding,
                            library_id=library['library_id'],physical_library_sha256=raw['sha256'],
                            source_id=library['source_contract']['id'],source_mm=copy.deepcopy(value['source_mm']),
                            initial_parent_count=library['initial_parent_count'],seed=library['seed'],
                            onset_measure=copy.deepcopy(onset),results={},scientific_statuses={})
                    item=components[key];tid=str(value['original_trigger_id']);binding={field:artifact[field] for field in ('ref','sha256')}
                    W.require(tid not in item['results'] or item['results'][tid]==binding,
                              'Keep one explicit saved parent result per source component and original ID; register distinct analyses separately.')
                    item['results'][tid]=binding;item['scientific_statuses'][tid]=value['status']
            rows=list(components.values());distinct=len({row['physical_library_sha256'] for row in rows})
            return dict(source_study=name,source_study_binding=dict(ref=original['manifest_ref'],sha256=original['manifest_sha256']),
                acquisition=copy.deepcopy(config['acquisition']),selected_original_trigger_ids=copy.deepcopy(config['original_trigger_ids']),
                components=rows,distinct_physical_library_count=distinct,
                inventory_status='available_distinct_libraries' if distinct>=2 else 'unavailable_need_two_distinct_parent_libraries',
                scope='Saved registered fixed-onset complete-parent components only. Arrival-prior targets are separate and are not eligible for this mixture. Original raw-library identities distinguish physical libraries; re-registering or copying one library does not create another source.')

    def parent_source_mixture(self,name,source_study,components):
        """Save explicit initial-parent source priors using existing per-ID results."""
        import gegi_parent_source_mixture as mixture
        study_name(name)
        W.require(type(components) is list and len(components)>=2 and all(type(row) is dict and
                  set(row)=={'component_id','initial_parent_weight'} and type(row['component_id']) is str and
                  type(row['initial_parent_weight']) in (int,float) and math.isfinite(row['initial_parent_weight']) and
                  row['initial_parent_weight']>0 for row in components) and
                  len({row['component_id'] for row in components})==len(components),
                  'Select at least two distinct complete-parent sources and enter their positive initial-parent prior weights.')
        with self.workflow._lock:
            original=self._job(source_study);config=self._configuration(original)
            W.require(name!=source_study,'Give the parent-source mixture a new analysis name.')
            inventory=self.parent_source_options(source_study);available={row['id']:row for row in inventory['components']}
            W.require(all(row['component_id'] in available for row in components),'Reload the registered complete-parent source inventory.')
            selected=[available[row['component_id']] for row in components]
            W.require(len({row['physical_library_sha256'] for row in selected})==len(selected),
                      'Select distinct original forward libraries; copies or repeated registrations of one library cannot stand for a second source.')
            specs=[dict(id=item['id'],initial_parent_weight=request['initial_parent_weight'],results=copy.deepcopy(item['results']),
                        source_study=item['source_study'],library=item['library'],library_id=item['library_id'],
                        physical_library_sha256=item['physical_library_sha256'],source_mm=copy.deepcopy(item['source_mm']),
                        onset_measure=copy.deepcopy(item['onset_measure']))
                   for request,item in zip(components,selected,strict=True)]
            points=[dict(id=item['id'],source_mm=copy.deepcopy(item['source_mm'])) for item in selected]
            declaration={'kind':mixture.DECLARATION_KIND,'weight_measure':mixture.WEIGHT_MEASURE,
                'selected_original_trigger_ids':copy.deepcopy(config['original_trigger_ids']),'components':specs,
                'source_study':inventory['source_study_binding'],'acquisition':copy.deepcopy(config['acquisition']),
                'source_points':points}
            result=mixture.summarize(self.root,declaration)
            base=OUTPUTS+'/'+name;manifest_ref=base+'/study.json';previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,'This analysis name already belongs to another saved study.')
            def save(ref,value):
                path=safe_path(self.root,ref);body=W.encoded(value)
                if path.exists():W.require(path.read_bytes()==body,'Preserve the existing complete-parent mixture; choose another name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(body)
                return dict(ref=ref,sha256=W.sha(path))
            result['declaration']=save(base+'/declaration.json',declaration);binding=save(base+'/result.json',result)
            manifest={'kind':artifacts.KIND,'title':name,'acquisition':copy.deepcopy(config['acquisition']),
                'source_model':'finite_complete_parent_source_mixture','source_points':points,
                'derived_from':declaration['source_study'],'stages':[],
                'artifacts':[dict(key='complete-parent-source-mixture',role='parent_source_mixture',
                    title='Saved complete-parent source mixture',kind=mixture.KIND,**binding)]}
            save(manifest_ref,manifest)
            return self.register(name,manifest_ref)

    def preparation_options(self):
        import gegi_study_preparation as preparation
        candidates=self.workflow.gegi_candidates();available=candidates.options();acquisitions=[]
        for job in available['jobs']:
            if job['status']!='completed':continue
            directory,report,digest=candidates._report(job['name'])
            with closing(storage._open_readonly(directory/storage.ARCHIVE_NAME)) as db:
                ids=[row[0] for row in db.execute("SELECT trigger_id FROM triggers WHERE decision='candidate' ORDER BY trigger_id")]
            rows=[]
            for calibration in available['calibrations']:
                matches=candidates._selected_interactions(report,digest,W.sha(safe_path(self.root,calibration['ref'])),ids)
                sealed={row['original_trigger_id']:row for row in matches}
                for tid in ids:
                    row=dict(original_trigger_id=tid,calibration_id=calibration['id'],status='unsupported',
                             unsupported_reason='No sealed interaction result for this original ID and calibration.')
                    if tid in sealed:
                        result=W.read(safe_path(self.root,sealed[tid]['ref']))
                        row.update(status=result['status'],fit_status=result['fit']['status'],sealed_fit_ref=sealed[tid]['ref'])
                        row.pop('unsupported_reason')
                    rows.append(row)
            acquisitions.append(dict(name=job['name'],label=job['name'],run_ref=directory.relative_to(self.root).as_posix(),
                report_sha256=digest,candidate_archive_sha256=report['artifacts'][storage.ARCHIVE_NAME]['sha256'],
                original_trigger_ids=ids,candidates=rows))
        return dict(acquisitions=acquisitions,calibrations=available['calibrations'],model_profiles=preparation.profiles(self.root))

    def prepare(self,name,acquisition_name,report_sha256,calibration_id,model_profile_id,original_trigger_ids,
                source_points,samples_per_stratum,seed_base,noise_draws,energy_refinement_steps=12,
                native_refinement_steps=3):
        """Create only bound metadata; the existing Run action starts scientific stages."""
        import gegi_study_preparation as preparation
        study_name(name)
        with self.workflow._lock:
            self.workflow._idle()
            planned=preparation.plan(self.root,self.workflow.gegi_candidates(),dict(name=name,candidate_name=acquisition_name,
                report_sha256=report_sha256,calibration_id=calibration_id,profile_id=model_profile_id,
                selected_original_trigger_ids=original_trigger_ids,source_points=source_points,
                samples_per_stratum=samples_per_stratum,seed_base=seed_base,draws_per_history=noise_draws,batch_size=32,
                energy_refinement_steps=energy_refinement_steps,native_refinement_steps=native_refinement_steps))
            documents=[*planned['documents'],dict(ref=planned['manifest_ref'],document=planned['manifest'])]
            destination=safe_path(self.root,OUTPUTS+'/'+name)
            for row in documents:
                path=safe_path(self.root,row['ref'])
                W.require(path.is_relative_to(destination),'Keep new study metadata inside its own named output directory.')
                if path.exists():W.require(W.read(path)==row['document'],'Preserve the existing study metadata; choose another study name.')
                else:
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(W.encoded(row['document']))
            return self.register(name,planned['manifest_ref'])

    def configure(self,name,acquisition_name,report_sha256,prepared_id):
        """Save references to the chosen full prepared group; never copy scientific outputs."""
        study_name(name)
        W.require(type(prepared_id) is str,'Choose one available prepared source input.')
        options=self.configuration_options()
        prepared=next((row for row in options['prepared_inputs'] if row.get('id')==prepared_id),None)
        W.require(prepared is not None and prepared['status']=='available','The prepared input is unavailable. Refresh the source-study configuration list.')
        W.require(acquisition_name in prepared['acquisition_names'] and report_sha256==prepared['report_sha256'],
                  'Choose the completed acquisition bound to this full prepared original-ID group.')
        candidates=self.workflow.gegi_candidates()
        archive,report,digest=candidates._database(acquisition_name,report_sha256)
        W.require(report['artifacts']['compton-candidates.sqlite']['sha256']==prepared['candidate_archive_sha256'],
                  'The selected acquisition archive differs from the prepared input.')
        source=safe_path(self.root,prepared['manifest_ref'])
        W.require(W.sha(source)==prepared['manifest_sha256'],'The prepared source configuration changed. Refresh the input list.')
        config=W.read(source)
        # Only the saved-study label and acquisition alias change; IDs/models/points/stages remain declared.
        config['title']=name;config['acquisition']['run_name']=acquisition_name
        config['prepared_from']=dict(ref=prepared['manifest_ref'],sha256=prepared['manifest_sha256'])
        manifest_ref=OUTPUTS+'/'+name+'/study.json';path=safe_path(self.root,manifest_ref)
        with self.workflow._lock:
            self.workflow._idle()
            previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest_ref,'This study name already belongs to another saved configuration.')
            if path.exists():
                W.require(W.read(path)==config,'Preserve the existing study configuration; choose another study name.')
            else:
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as stream:stream.write(W.encoded(config))
            return self.register(name,manifest_ref)

    def source_holdout(self,name,declaration_ref):
        """Score an explicitly selected, frozen multi-acquisition declaration."""
        import gegi_source_position_holdout as holdout
        base=OUTPUTS+'/'+study_name(name)
        manifest=base+'/study.json'
        W.require(type(declaration_ref) is str and declaration_ref.startswith('.local/')
                  and declaration_ref.endswith('.json'),'Choose a local holdout declaration.')
        with self.workflow._lock:
            previous=self.jobs.get(name)
            W.require(previous is None or previous['manifest_ref']==manifest,'Use a different study name.')
            declaration=safe_path(self.root,declaration_ref)
            output=safe_path(self.root,base+'/holdout.json')
            path=safe_path(self.root,manifest)
            W.require(not path.exists() or output.is_file(),'This name belongs to another study.')
            item=dict(ref=declaration_ref,sha256=W.sha(declaration))
            holdout.run(self.root,item,output,study=path)
            return self.register(name,manifest)

    def register(self,name,manifest_ref):
        study_name(name)
        W.require(type(manifest_ref) is str and manifest_ref.startswith('.local/'),'Use a prepared project-local study manifest.')
        config=artifacts.load(self.root,manifest_ref);digest=config['manifest_sha256']
        with self.workflow._lock:
            previous=self.jobs.get(name)
            W.require(previous is None or (previous['manifest_ref']==manifest_ref and previous['manifest_sha256']==digest),
                      'This study name already belongs to another saved configuration.')
            if previous is None:
                self.jobs[name]=dict(name=name,status='ready',archived=False,manifest_ref=manifest_ref,manifest_sha256=digest,
                                     config=config,error=None,registered_utc=W.utc())
            view=self.state(name);self.jobs[name]['status']=view['status'];self._persist()
            return view

    def state(self,name):
        return self._snapshot(name)[0]

    def _snapshot(self,name):
        with self.workflow._lock:
            job=self._job(name);view=copy.deepcopy(job)
            try:
                config=self._configuration(job);result=artifacts.results(self.root,config)
                stages=copy.deepcopy(result['stages']);view['stages']=stages
                for row in stages:
                    if row['kind'] not in EXECUTABLE and row['status']!='completed':row['status']='unsupported'
                active=job['status'] in ('running','stop_requested')
                if active and name not in self._running and W.identity_ended(job.get('driver')):
                    view.update(status='interrupted',error='The previous worker ended. Resume reuses completed stages.')
                elif not active and job['status'] not in ('stopped','interrupted','failed'):
                    view['status']=('completed' if all(row['status']=='completed' for row in stages) else
                                    'ready' if any(row['status']=='prepared' for row in stages) else 'unsupported')
                if job.get('current_stage'):
                    for row in stages:
                        if row['key']==job['current_stage'] and row['status']!='completed':
                            row['status']='running' if active else row['status']
                view['config']['_artifact_binding_status']=dict(config.get('_artifact_binding_status',{}))
                return view,result
            except (OSError,ValueError,W.ControlError) as error:
                return dict(view,status='invalid',stages=view.get('stages',[]),error=str(error)),None

    def results(self,name):
        state,result=self._snapshot(name)
        if result is None:return dict(state,summary={'status':'invalid'},artifacts=[])
        return dict(result,name=name,status=state['status'],archived=state['archived'],config=state['config'],error=state.get('error'),
                    m6=dict(status=state['status'],stages=state['stages'],stop_at_stage_boundary=True,
                            configuration_unchanged=True))

    def start(self,name):
        with self.workflow._lock:
            job=self._job(name)
            W.require(not job.get('archived',False),'Restore this archived source study before running or resuming it.')
            view=self.state(name)
            if view['status'] in ('completed','running','stop_requested'):
                return dict(view,reused=view['status']=='completed')
            W.require(view['status'] not in ('invalid','unsupported'),view.get('error') or 'This study has no supported prepared stage to run.')
            self.workflow._idle();self._configuration(job,reload=True)
            reservation='gegi-study-'+name;self.workflow._active=reservation
            stop=threading.Event();self._stops[name]=stop;self._running.add(name)
            job.update(status='running',started_utc=W.utc(),error=None,driver=None);self._persist()
            thread=threading.Thread(target=self._work,args=(job,stop,reservation),daemon=True,name=reservation)
            try:thread.start()
            except RuntimeError:
                self._running.discard(name);self._stops.pop(name,None);self.workflow._active=None
                job.update(status='failed',error='The source-study worker did not start.');self._persist();raise
            return self.state(name)

    def resume(self,name):
        return self.start(name)

    def archive(self,name):
        with self.workflow._lock:
            job=self._job(name)
            W.require(job['status'] not in ('running','stop_requested') and name not in self._running,
                      'Stop the running study at a stage boundary before archiving it.')
            job['archived']=True;self._persist()
            return self.state(name)

    def restore(self,name):
        with self.workflow._lock:
            job=self._job(name);job['archived']=False;self._persist()
            return self.state(name)

    def stop(self,name):
        with self.workflow._lock:
            job=self._job(name)
            W.require(name in self._stops,'Choose a source study running in this Control session.')
            self._stops[name].set();job['status']='stop_requested';self._persist()
            return self.state(name)

    def _stage_arguments(self,job,stage):
        arguments=['stage','--manifest','../'+job['manifest_ref'],
                   '--manifest-sha256',job['manifest_sha256'],'--stage-key',stage['key']]
        if os.name=='nt' and stage['kind'] in ('native','full_prepare','comparison','source_native_fit'):
            # Retain the original Windows native/resampling arithmetic, including exact crop bytes.
            argv=[sys.executable,'-B']
            if Path(sys.executable).name.casefold() in ('pvpython','pvpython.exe'):
                argv[1:1]=['--no-mpi','--disable-registry']
            arguments[arguments.index('--manifest')+1]=str(safe_path(self.root,job['manifest_ref']))
            return argv+[str(self.root/'tools/gegi_study_control.py'),*arguments]
        return W.transport_prefix(self.root)+['env','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1',
                    'python','-B','../tools/gegi_study_control.py',*arguments]

    def _work(self,job,stop,reservation):
        name=job['name'];directory=safe_path(self.root,OUTPUTS+'/'+name);directory.mkdir(parents=True,exist_ok=True)
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None,self.root)
                config=self._configuration(job,reload=True)
                for stage in config.get('stages',[]):
                    existing,_=artifacts.stage_result(self.root,config,stage)
                    if existing['status']=='completed':continue
                    if stage['kind'] not in EXECUTABLE or existing['status']=='unsupported':continue
                    if stop.is_set():job['status']='stopped';return
                    with self.workflow._lock:
                        job['current_stage']=stage['key'];self._persist()
                    argv=self._stage_arguments(job,stage)
                    def spawned(pid,identity):
                        with self.workflow._lock:
                            job['driver']=dict(pid=pid,identity=identity);self._persist()
                    with (directory/'worker.log').open('a',encoding='utf-8') as log:
                        result=self.runner(argv,cwd=self.root,env=os.environ.copy(),on_output=log.write,on_spawn=spawned)
                    W.require(result['exit_code']==0,'Source-study stage failed. Inspect '+(directory/'worker.log').relative_to(self.root).as_posix())
                    job['driver']=None
                rows=artifacts.results(self.root,config)['stages']
                job['status']='completed' if all(row['status']=='completed' for row in rows) else 'unsupported'
        except Exception as error:
            job.update(status='failed',error=str(error)[:1200])
        finally:
            with self.workflow._lock:
                job['finished_utc']=W.utc();job.pop('current_stage',None);self._persist()
                self._running.discard(name);self._stops.pop(name,None)
                if self.workflow._active==reservation:self.workflow._active=None


def execute_stage(manifest_path,manifest_sha256,stage_key):
    """Scientific imports execute only in the existing platform scientific Python."""
    path=Path(manifest_path).resolve()
    W.require(path.is_relative_to(W.ROOT) and W.sha(path)==manifest_sha256,'The frozen study configuration changed.')
    config=artifacts.load(W.ROOT,path.relative_to(W.ROOT).as_posix())
    stage=next((row for row in config.get('stages',[]) if row['key']==stage_key),None)
    W.require(stage is not None,'Select a declared source-study stage.')
    saved,_=artifacts.stage_result(W.ROOT,config,stage)
    if saved['status']=='completed':return dict(status='completed',reused=True)
    W.require(saved['status']!='unsupported' and stage['kind'] in EXECUTABLE,'This source-study stage is not supported.')
    output=safe_path(W.ROOT,stage['output_ref'])
    if stage['kind'] in ('parent_arrival_fit','parent_arrival_diagnostic'):
        import gegi_parent_arrival_evaluation as evaluation
        plan=stage['inputs']['plan'];plan_path=output.parent/'plan.json'
        W.require(plan['ref']==plan_path.relative_to(W.ROOT).as_posix() and W.sha(plan_path)==plan['sha256'],
                  'Run the explicitly prepared arrival plan in its own output directory.')
        if stage['kind']=='parent_arrival_fit':evaluation.fit_proposals(output.parent)
        else:evaluation.evaluate(output.parent)
    elif stage['kind']=='parent_history_diagnostic':
        import gegi_parent_history_evaluation as evaluation
        plan=stage['inputs']['plan']
        W.require(plan['ref']==(output.parent/'plan.json').relative_to(W.ROOT).as_posix(),
                  'Run the explicitly bound complete-parent plan in its own output directory.')
        evaluation.evaluate(output.parent)
    elif stage['kind']=='source_native_prepare':
        import gegi_source_native_proposal as preparation
        preparation.prepare(output.parent,safe_path(W.ROOT,stage['experiment_ref']),
                            safe_path(W.ROOT,stage['archive_ref']))
    elif stage['kind']=='source_native_fit':
        import gegi_source_native_proposal as refinement
        refinement.run(output.parent)
    elif stage['kind']=='source_native_shapes':
        from gegi_source_native_shapes import build
        build(output,safe_path(W.ROOT,stage['plan_ref']),safe_path(W.ROOT,stage['result_ref']))
    elif stage['kind']=='latent_prepare':
        if stage['proposal']=='guided':
            import gegi_candidate_latent_prepare as preparation
            preparation.prepare(output.parent,safe_path(W.ROOT,stage['experiment_ref']))
        elif stage['proposal']=='kn':
            import gegi_kn_history_proposal as preparation
            preparation.prepare(output.parent,safe_path(W.ROOT,stage['experiment_ref']),
                                safe_path(W.ROOT,stage['reference_prefix_ref']))
        else:raise W.ControlError('The declared latent proposal is not supported.')
    elif stage['kind']=='native':
        import gegi_candidate_latent_integral as integral
        integral.collect(output.parent)
    elif stage['kind']=='full_prepare':
        import gegi_full_context_integral as full
        full.prepare(output.parent,safe_path(W.ROOT,stage['prefix_ref']),
                     safe_path(W.ROOT,stage['archive_ref']),stage['original_trigger_id'])
    elif stage['kind']=='numerator':
        import gegi_full_context_integral as full
        full.score(output.parent)
    elif stage['kind']=='selection':
        import gegi_full_context_selection_mass as selection
        selection.run(output.parent,safe_path(W.ROOT,stage['full_output_ref']),safe_path(W.ROOT,stage['archive_ref']),
            draws_per_history=stage['draws_per_history'],seed_base=stage['noise_seed_base'],batch_size=stage['batch_size'])
    elif stage['kind']=='comparison':
        from gegi_source_comparison import summarize
        result=summarize(W.ROOT,config,stage)
        output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('xb') as stream:stream.write(W.encoded(result))
    else:
        import gegi_conditional_normalization as normalization
        import gegi_candidate_latent_integral as integral
        result=normalization.analyze([safe_path(W.ROOT,ref) for ref in stage['numerator_refs']],
                                     [safe_path(W.ROOT,ref) for ref in stage['selection_refs']])
        output.parent.mkdir(parents=True,exist_ok=True);integral.write_new(output,result)
    return dict(status='completed',output_ref=stage['output_ref'])


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('stage',choices=('stage',))
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--manifest-sha256',required=True)
    parser.add_argument('--stage-key',required=True);args=parser.parse_args()
    print(json.dumps(execute_stage(args.manifest,args.manifest_sha256,args.stage_key),allow_nan=False))


if __name__=='__main__':main()
