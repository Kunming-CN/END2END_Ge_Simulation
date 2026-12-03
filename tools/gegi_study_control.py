"""Control jobs for prepared source studies, reusing saved scientific stages."""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import re
import threading

import gegi_study_artifacts as artifacts
from local_ui_jobs import run_command, safe_path
import scenario_workflow as W

KIND='local_gegi_study_control_v1'
STATE='.local/local-control-v1/gegi-study-jobs.json'
OUTPUTS='.local/gegi-source-studies'
NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')
EXECUTABLE={'numerator','selection','normalization'}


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
            return dict(studies=[{key:job[key] for key in ('name','status','manifest_ref')} for job in self.jobs.values()],
                        source_models=artifacts.source_models())

    def register(self,name,manifest_ref):
        study_name(name)
        W.require(type(manifest_ref) is str and manifest_ref.startswith('.local/'),'Use a prepared project-local study manifest.')
        config=artifacts.load(self.root,manifest_ref);digest=W.sha(safe_path(self.root,manifest_ref))
        with self.workflow._lock:
            self.workflow._idle()
            previous=self.jobs.get(name)
            W.require(previous is None or (previous['manifest_ref']==manifest_ref and previous['manifest_sha256']==digest),
                      'This study name already belongs to another saved configuration.')
            if previous is None:
                self.jobs[name]=dict(name=name,status='ready',manifest_ref=manifest_ref,manifest_sha256=digest,
                                     config=config,error=None,registered_utc=W.utc())
            view=self.state(name);self.jobs[name]['status']=view['status'];self._persist()
            return view

    def state(self,name):
        with self.workflow._lock:
            job=self._job(name);view=copy.deepcopy(job)
            try:
                config=self._configuration(job);result=artifacts.results(self.root,config)
                stages=result['stages'];view['stages']=stages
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
                view['config']=copy.deepcopy(config)
                return view
            except (OSError,ValueError,W.ControlError) as error:
                return dict(view,status='invalid',stages=view.get('stages',[]),error=str(error))

    def results(self,name):
        state=self.state(name)
        if state['status']=='invalid':return dict(state,summary={'status':'invalid'},artifacts=[])
        result=artifacts.results(self.root,state['config'])
        return dict(result,name=name,status=state['status'],config=state['config'],error=state.get('error'),
                    m6=dict(status=state['status'],stages=state['stages'],stop_at_stage_boundary=True,
                            configuration_unchanged=True))

    def start(self,name):
        with self.workflow._lock:
            job=self._job(name);view=self.state(name)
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

    def stop(self,name):
        with self.workflow._lock:
            job=self._job(name)
            W.require(name in self._stops,'Choose a source study running in this Control session.')
            self._stops[name].set();job['status']='stop_requested';self._persist()
            return self.state(name)

    def _work(self,job,stop,reservation):
        name=job['name'];directory=safe_path(self.root,OUTPUTS+'/'+name);directory.mkdir(parents=True,exist_ok=True)
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None,self.root)
                config=self._configuration(job,reload=True)
                for stage in config.get('stages',[]):
                    existing=next(row for row in artifacts.results(self.root,config)['stages'] if row['key']==stage['key'])
                    if existing['status']=='completed':continue
                    if stage['kind'] not in EXECUTABLE or existing['status']=='unsupported':continue
                    if stop.is_set():job['status']='stopped';return
                    with self.workflow._lock:
                        job['current_stage']=stage['key'];self._persist()
                    argv=W.transport_prefix(self.root)+['env','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1',
                        'python','-B','../tools/gegi_study_control.py','stage','--manifest','../'+job['manifest_ref'],
                        '--manifest-sha256',job['manifest_sha256'],'--stage-key',stage['key']]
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
    saved=next(row for row in artifacts.results(W.ROOT,config)['stages'] if row['key']==stage_key)
    if saved['status']=='completed':return dict(status='completed',reused=True)
    W.require(saved['status']!='unsupported' and stage['kind'] in EXECUTABLE,'This source-study stage is not supported.')
    output=safe_path(W.ROOT,stage['output_ref'])
    if stage['kind']=='numerator':
        import gegi_full_context_integral as full
        full.score(output.parent)
    elif stage['kind']=='selection':
        import gegi_full_context_selection_mass as selection
        selection.run(output.parent,safe_path(W.ROOT,stage['full_output_ref']),safe_path(W.ROOT,stage['archive_ref']),
            draws_per_history=stage['draws_per_history'],seed_base=stage['noise_seed_base'],batch_size=stage['batch_size'])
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
