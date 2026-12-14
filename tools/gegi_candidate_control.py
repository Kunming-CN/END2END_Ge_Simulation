"""Protected Control jobs and bounded saved views for fresh mixed-source GeGI runs."""

import copy
from contextlib import closing
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import threading
import traceback
import zlib

import numpy as np

import gegi_candidate_storage as storage
import gegi_digital_readout as digital
import gegi_exposure_stream as stream
import gegi_pulse_stream as pulse
from local_ui_jobs import safe_path, run_command
import scenario_workflow as W


OUTPUTS = '.local/gegi-candidate-runs'
STATE = '.local/local-control-v1/gegi-candidate-jobs.json'
KIND = 'local_gegi_candidate_control_v1'
REPORT_KIND = 'gegi_candidate_acquisition_v1'
REPORT_NAME = 'candidate-acquisition.json'
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z')
STARTUP_POLICY = 'new_parent_decays_empty_daughters_at_start'
STEADY_POLICY = 'secular_equilibrium_poisson_daughters_v1'
PLANE_KIND = 'gegi_continuous_measured_plane_backprojection_v1'
ANALYSIS_KIND = 'gegi_candidate_measured_imaging_v1'
SHARED_PLANE_KIND = 'gegi_candidate_shared_strip_plane_v1'
PLANE_PRIORS = ('uniform-area', 'uniform-solid-angle')
MAP_NAME = re.compile(r'candidate-imaging(?:-[A-Za-z0-9_-]+)?\.json\.gz\Z')
RANGE_NAME = re.compile(r'candidate-range(?:-[A-Za-z0-9_-]+)?\.json\Z')
RANGE_KIND = 'gegi_candidate_conditional_range_v1'
RANGE_SOURCES = ('gegi_candidate_range.py', 'gegi_source_range.py', 'gegi_joint_imaging.py', 'gegi_candidate_records.py')
RANGE_WINDOWS = ('661.657_keV', '1173.23_keV', '1332.49_keV', 'cobalt_both_lines')
CONTRIBUTOR_PAGE_SIZE = 10


def _name(value):
    W.require(type(value) is str and NAME.fullmatch(value), 'Use a new name of 1–48 letters, numbers, underscores or hyphens.')
    return value


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _selected_geometry(view):
    analysis = view['candidate_analysis']
    return (analysis['scope'] == 'explicit_selected_candidates'
            and analysis.get('interaction_original_trigger_ids') == analysis['selected_original_trigger_ids']
            and len(analysis['selected_original_trigger_ids']) >= 2)


def _matching_analysis(view, recipe):
    if recipe.get('selected_original_trigger_ids') is not None:
        from gegi_candidate_subset import identity, SCOPE
        return (view['candidate_analysis']['scope'] == SCOPE and
                view['candidate_analysis'].get('subset_recipe') == identity(recipe))
    return (view['candidate_analysis']['scope'] == 'all_two_strip_candidates'
            and view['input_sha256']['calibration'] == recipe['calibration_sha256']
            and all(view['grid'][key] == recipe[arg] for key, arg in
                    (('assumed_z_mm', 'z_mm'), ('extent_mm', 'extent_mm'), ('step_mm', 'step_mm')))
            and view['model']['angular_nuisance_sigma_deg'] == recipe['sigma_deg']
            and view['model']['plane_prior'] == recipe['plane_prior']
            and view['candidate_analysis'].get('compatibility', False) == recipe.get('compatibility', False)
            and view['candidate_analysis'].get('include_shared_strip', False) == recipe.get('include_shared_strip', False)
            and (not recipe.get('include_shared_strip') or
                 view['shared_strip_plane']['scope'] == 'all_shared_strip_candidates')
            and view['input_sha256'].get('lateral_calibration') == recipe.get('lateral_calibration_sha256'))


def _checked_layers(layers, nx, ny, denominator):
    W.require('all' in layers and 'other_energy' in layers, 'Missing saved source-plane layers.')
    counts = ('triggers', 'triggers_with_geometry', 'allowed_hypotheses', 'hypotheses')
    masses = ('projected_mass', 'unresolved_mass')
    for layer in layers.values():
        W.require(all(type(layer[key]) is int and layer[key] >= 0 for key in counts)
                  and all(_finite(layer[key]) and layer[key] >= 0 for key in masses)
                  and len(layer['mass']) == ny and all(len(row) == nx and all(_finite(v) and v >= 0 for v in row)
                      for row in layer['mass'])
                  and math.isclose(math.fsum(v for row in layer['mass'] for v in row), layer['projected_mass'], abs_tol=1e-9)
                  and math.isclose(layer['projected_mass']+layer['unresolved_mass'], layer['triggers'], abs_tol=1e-9),
                  'Saved source-plane mass or dimensions differ.')
    W.require(layers['all']['triggers'] == denominator, 'Saved plane trigger denominator differs.')
    for key in (*counts, *masses):
        W.require(math.isclose(layers['all'][key], math.fsum(row[key] for label, row in layers.items() if label != 'all'), abs_tol=1e-9),
                  'Saved plane energy layers do not reconcile.')


def _shared_plane_view(saved, nx, ny, primary_ids):
    plane = saved.get('shared_strip_plane')
    declared = saved['candidate_analysis'].get('include_shared_strip', False)
    W.require(type(declared) is bool and declared == (plane is not None), 'Saved shared-strip plane binding differs.')
    if plane is None:
        return None
    ids = [row['original_trigger_id'] for row in plane['triggers']]
    population = plane['population']; count = population['shared_strip_candidates']
    omitted = plane['omitted_original_trigger_count']
    W.require(plane['kind'] == SHARED_PLANE_KIND and plane['scope'] in ('all_shared_strip_candidates', 'explicit_shared_strip_subset')
              and (plane['scope'] != 'all_shared_strip_candidates' or omitted == 0)
              and type(omitted) is int and omitted >= 0 and len(ids)+omitted == count
              and count == sum(population['shared_topology_counts'].values()) == sum(population['shared_fit_input_status'].values())
              and len(ids) == sum(plane['fit_status_counts'].values())
              and population['saved_candidates'] == saved['candidate_analysis']['saved_candidates']
              and count <= saved['candidate_analysis']['retained_candidates_outside_two_strip_scope']
              and all(type(tid) is int and tid > 0 for tid in ids)
              and ids == sorted(set(ids)) and not set(ids).intersection(primary_ids),
              'Saved shared-strip trigger identities or counts differ.')
    _checked_layers(plane['layers'], nx, ny, len(ids))
    return {key: value for key, value in plane.items() if key != 'triggers'} | {'original_trigger_ids': ids}


class CandidateControl:
    def __init__(self, workflow, *, runner=None, analysis_runner=None):
        self.workflow = workflow
        self.root = workflow.root
        self.runner = runner
        self.analysis_runner = analysis_runner or run_command
        self._analysis_cache = {}
        self._contributors_cache = None
        self._analysis_running = set()
        self._reconstruction_running = set()
        self._reconstruction_stops = {}
        self._reconstruction_hashes = {}
        self.jobs = {}
        self._stop_events = {}
        self._verified_stores = {}
        self.state_path = safe_path(self.root, STATE)
        if self.state_path.is_file():
            state = W.read(self.state_path)
            W.require(state.get('kind') == KIND and type(state.get('jobs')) is list,
                      'Saved mixed-source Control state needs inspection.')
            for original in state['jobs']:
                job = copy.deepcopy(original)
                _name(job['name'])
                if job['status'] in ('running', 'stop_requested'):
                    job.update(status='interrupted', error='The previous Control session ended. Saved partial files are preserved.')
                self.jobs[job['name']] = job
                for key, kind in (('analysis', 'imaging'), ('range_analysis', 'range')):
                    analysis = job.get(key)
                    if analysis and analysis['status'] == 'running' and not W.identity_ended(analysis.get('driver')):
                        self.workflow._active = f"gegi-candidate-{kind}-{job['name']}"
                reconstruction = job.get('reconstruction')
                if reconstruction and reconstruction['status'] == 'running' and not W.identity_ended(reconstruction.get('driver')):
                    self.workflow._active = f"gegi-candidate-reconstruction-{job['name']}"

    def _directory(self, name):
        _name(name)
        return safe_path(self.root, self.jobs.get(name, {}).get('run_ref', OUTPUTS + '/' + name))

    def _persist(self):
        W.write(self.state_path, {'kind': KIND, 'jobs': list(self.jobs.values())})

    def _resumable(self, directory):
        path = safe_path(directory, storage.ARCHIVE_NAME)
        if not path.is_file() or safe_path(directory, REPORT_NAME).exists():
            return False
        try:
            with closing(storage._open_readonly(path)) as db:
                checkpoint = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='checkpoint'").fetchone()
                return bool(checkpoint and db.execute('SELECT 1 FROM checkpoint WHERE singleton=1').fetchone())
        except sqlite3.DatabaseError:
            return False

    def _report(self, name, expected=None):
        directory = self._directory(name)
        path = safe_path(directory, REPORT_NAME)
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        W.require(expected is None or expected == digest, 'The opened acquisition report changed. Reopen the saved run.')
        report = json.loads(raw)
        W.require(report.get('kind') == REPORT_KIND and report.get('status') == 'completed',
                  'Choose a completed candidate acquisition; partial files remain available for inspection.')
        return directory, report, digest

    def _database(self, name, expected):
        directory, report, digest = self._report(name, expected)
        path = safe_path(directory, storage.ARCHIVE_NAME)
        artifact = report['artifacts'][storage.ARCHIVE_NAME]
        stat = path.stat()
        signature = (stat.st_size, stat.st_mtime_ns, artifact['sha256'])
        if self._verified_stores.get(name) != signature:
            W.require(stat.st_size == artifact['bytes'] and W.sha(path) == artifact['sha256'],
                      'Saved candidate signals differ from the completed acquisition.')
            summary = storage.store_summary(path)
            W.require(summary['status'] == 'completed', 'The candidate signal store is incomplete.')
            self._verified_stores[name] = signature
        return path, report, digest

    def options(self):
        """Read only immediate result folders; discovery starts no acquisition."""
        with self.workflow._lock:
            jobs = {name: {'name': name, 'status': job['status']} for name, job in self.jobs.items()}
        parent = safe_path(self.root, OUTPUTS)
        if parent.is_dir():
            for child in sorted(parent.iterdir(), key=lambda p: p.name.casefold()):
                if not NAME.fullmatch(child.name):
                    continue
                directory = self._directory(child.name)
                if safe_path(directory, REPORT_NAME).is_file():
                    jobs[child.name] = {'name': child.name, 'status': 'completed'}
        busy = self.workflow.own_busy() or self.workflow._peer_busy()
        for name, job in jobs.items():
            job.update(self.workflow.run_trash().eligibility('candidate', name, busy=busy))
        import gegi_candidate_reconstruction as reconstruction
        return {'kind': KIND, 'jobs': list(jobs.values()), 'calibrations': self._calibrations(),
            'reconstruction_calibrations': reconstruction.calibrations(self.root, self._calibrations(), self._reconstruction_sha),
            'lateral_calibrations': self._calibrations(lateral=True), 'defaults': {
            'mode': 'duration', 'duration_s': 5, 'maximum_duration_s': None,
            'primary_count': 100, 'maximum_primary_count': None, 'seed': 20261120,
            'activities_bq': [185000, 37000], 'positions_mm': [[-40, 0, 40], [40, 0, 40]]},
            'new_science_calls': 0}

    def register(self, name, run_ref):
        """Register a completed project-local archive in place, without copying it."""
        _name(name)
        W.require(type(run_ref) is str and run_ref.startswith('.local/'),
                  'Enter a completed acquisition folder relative to .local/ in this project.')
        directory = safe_path(self.root, run_ref)
        report = W.read(safe_path(directory, REPORT_NAME))
        W.require(report.get('kind') == REPORT_KIND and report.get('status') == 'completed' and
                  report.get('verification', {}).get('status') == 'verified_exact',
                  'Register a completed, exactly verified candidate acquisition.')
        with self.workflow._lock:
            self.workflow._idle()
            previous = self.jobs.get(name)
            W.require(previous is None or previous.get('run_ref') == run_ref,
                      'This saved name already identifies another acquisition.')
            W.require(previous is not None or not safe_path(self.root, OUTPUTS+'/'+name).exists(),
                      'This saved name already identifies another acquisition.')
            self.jobs.setdefault(name, {'name': name, 'status': 'completed', 'run_ref': run_ref,
                                       'report_sha256': W.sha(directory/REPORT_NAME)})
            try:
                self._database(name, self.jobs[name]['report_sha256'])
            except Exception:
                if previous is None:
                    del self.jobs[name]
                raise
            self._persist()
        return self.state(name)

    def _reconstruction_sha(self, path):
        stamp = path.stat(); signature = (stamp.st_size, stamp.st_mtime_ns)
        cached = self._reconstruction_hashes.get(path)
        if cached is None or cached[0] != signature:
            cached = (signature, W.sha(path))
            self._reconstruction_hashes[path] = cached
        return cached[1]

    def _reconstruction_request(self, name, report_sha256, trigger_id, calibration_id):
        import gegi_candidate_reconstruction as reconstruction
        W.require(type(trigger_id) is int and trigger_id > 0, 'Choose a positive original trigger ID.')
        archive, _, digest = self._database(name, report_sha256)
        with closing(storage._open_readonly(archive)) as db:
            W.require(db.execute('SELECT 1 FROM triggers WHERE trigger_id=?', (trigger_id,)).fetchone() is not None,
                      'This original trigger ID is absent from the acquisition.')
        calibration = next((row for row in reconstruction.calibrations(self.root, self._calibrations(), self._reconstruction_sha)
                            if row['id'] == calibration_id), None)
        W.require(calibration is not None, 'Import the matching center and direct-position calibration banks and refresh.')
        recipe = {'name': name, 'report_sha256': digest, 'trigger_id': trigger_id, 'calibration_id': calibration_id,
            'run_ref': archive.parent.relative_to(self.root).as_posix(),
            'center_ref': calibration['center_ref'], 'direct_ref': calibration['direct_ref'],
            'input_sha256': reconstruction.inputs(archive.parent, safe_path(self.root, calibration['center_ref']),
                                                 safe_path(self.root, calibration['direct_ref']), self._reconstruction_sha),
            'source_sha256': {ref: self._reconstruction_sha(safe_path(self.root, 'tools/'+ref)) for ref in
                             ('gegi_candidate_reconstruction.py', 'gegi_candidate_blind_fit.py', 'gegi_center_native_seed.py',
                              'gegi_native_local_fit.py', 'gegi_direct_position_calibration.py',
                              'gegi_campaign_response.py')}}
        output_ref = reconstruction.OUTPUTS+'/'+name+'/'+W.digest(recipe)
        return recipe, output_ref

    def reconstruction(self, name, report_sha256, trigger_id, calibration_id):
        import gegi_candidate_reconstruction as reconstruction
        recipe, output_ref = self._reconstruction_request(name, report_sha256, trigger_id, calibration_id)
        result = reconstruction.completed(safe_path(self.root, output_ref), recipe)
        saved_request = None
        if result is None:
            report = W.read(safe_path(self.root, recipe['run_ref'])/REPORT_NAME)
            matches = self._selected_interactions(report, recipe['report_sha256'],
                recipe['input_sha256']['center_calibration'], [trigger_id], input_sha256=recipe['input_sha256'])
            if matches:
                output = safe_path(self.root, matches[0]['ref']).parent
                result = reconstruction.completed(output, recipe)
                output_ref = output.relative_to(self.root).as_posix()
                saved_request = W.read(output/'request.json')
        response = {'name': name, 'report_sha256': recipe['report_sha256'], 'original_trigger_id': trigger_id,
                    'calibration_id': calibration_id, 'status': 'completed' if result else 'not_started'}
        if result:
            response.update(result=result, output=output_ref)
            if saved_request is not None:
                response.update(reused_saved_result=True, saved_source_sha256=saved_request['source_sha256'])
            return response
        with self.workflow._lock:
            job = self._reconcile_reconstruction(name)
            if job and job.get('selected_original_trigger_ids') is not None:
                if job['report_sha256'] == recipe['report_sha256'] and job['calibration_id'] == calibration_id:
                    row = next((row for row in job['candidates']
                                if row['original_trigger_id'] == trigger_id and row['output'] == output_ref), None)
                    if row:
                        response.update(copy.deepcopy(row))
                        if job.get('stop_requested') and job['status'] == 'running':
                            response['stop_requested'] = True
            elif job and job.get('output') == output_ref:
                response.update(copy.deepcopy(job))
        return response

    def _reconcile_reconstruction(self, name):
        """Reconcile an ended child without starting or adopting computation; caller holds the lock."""
        item = self.jobs.get(name, {}).get('reconstruction')
        if (item and item['status'] == 'running' and name not in self._reconstruction_running
                and W.identity_ended(item.get('driver'))):
            error = 'The previous session ended; completed stages remain saved.'
            item.update(status='interrupted', error=error, finished_utc=W.utc())
            for row in item.get('candidates', []):
                if row['status'] == 'running':
                    row.update(status='interrupted', error=error)
            if 'active_original_trigger_id' in item:
                item['active_original_trigger_id'] = None
            self._persist()
            if self.workflow._active == 'gegi-candidate-reconstruction-'+name:
                self.workflow._active = None
        return item

    def reconstruct(self, name, report_sha256, trigger_id, calibration_id):
        state = self.reconstruction(name, report_sha256, trigger_id, calibration_id)
        if state['status'] in ('completed', 'running'):
            return state
        recipe, output_ref = self._reconstruction_request(name, report_sha256, trigger_id, calibration_id)
        output = safe_path(self.root, output_ref)
        with self.workflow._lock:
            self.workflow._idle()
            output.mkdir(parents=True, exist_ok=True)
            request = safe_path(output, 'request.json')
            if request.exists():
                W.require(W.read(request) == recipe, 'Saved reconstruction request changed; preserve it for inspection.')
            else:
                W.write(request, recipe)
            job = self.jobs.setdefault(name, {'name': name, 'status': 'completed', 'report_sha256': report_sha256})
            item = {'name': name, 'report_sha256': recipe['report_sha256'], 'original_trigger_id': trigger_id,
                    'calibration_id': calibration_id, 'status': 'running', 'started_utc': W.utc(), 'output': output_ref}
            job['reconstruction'] = item
            return self._launch_reconstruction(job, item, self._reconstruction_work, recipe)

    def reconstruct_selected(self, name, report_sha256, trigger_ids, calibration_id):
        """Persist one original-ID group and run only its missing reconstructions in order."""
        W.require(type(trigger_ids) in (list, tuple) and len(trigger_ids) > 0
                  and all(type(tid) is int and tid > 0 for tid in trigger_ids)
                  and len(set(trigger_ids)) == len(trigger_ids),
                  'Choose distinct positive original trigger IDs for reconstruction.')
        ids = sorted(trigger_ids)
        with self.workflow._lock:
            previous = self._reconcile_reconstruction(name)
            if (previous and previous['status'] == 'running'
                    and previous.get('selected_original_trigger_ids') == ids
                    and previous['report_sha256'] == report_sha256
                    and previous['calibration_id'] == calibration_id):
                return copy.deepcopy(previous)
        rows = []; requests = {}
        for tid in ids:
            saved = self.reconstruction(name, report_sha256, tid, calibration_id)
            if saved['status'] == 'completed':
                rows.append({'original_trigger_id': tid, 'status': 'completed', 'output': saved['output'],
                             'fit_status': saved['result']['status']})
            else:
                recipe, output_ref = self._reconstruction_request(name, report_sha256, tid, calibration_id)
                rows.append({'original_trigger_id': tid, 'status': 'queued', 'output': output_ref})
                requests[tid] = recipe
        with self.workflow._lock:
            previous = self._reconcile_reconstruction(name)
            if (previous and previous['status'] == 'running'
                    and previous.get('selected_original_trigger_ids') == ids
                    and previous['report_sha256'] == report_sha256
                    and previous['calibration_id'] == calibration_id):
                return copy.deepcopy(previous)
            self.workflow._idle()
            if (previous and previous.get('selected_original_trigger_ids') == ids
                    and previous['report_sha256'] == saved['report_sha256']
                    and previous['calibration_id'] == calibration_id):
                prior_rows = {row['original_trigger_id']: row for row in previous['candidates']}
                for row in rows:
                    prior = prior_rows[row['original_trigger_id']]
                    if prior['output'] == row['output']:
                        last_error = prior.get('last_error') or (prior.get('error') if prior['status'] == 'failed' else None)
                        if last_error:
                            row['last_error'] = last_error
            for row in rows:
                if row['status'] == 'completed':
                    continue
                output = safe_path(self.root, row['output']); output.mkdir(parents=True, exist_ok=True)
                request = output/'request.json'; recipe = requests[row['original_trigger_id']]
                if request.exists():
                    W.require(W.read(request) == recipe, 'Saved reconstruction request changed; preserve it for inspection.')
                else:
                    W.write(request, recipe)
            digest = saved['report_sha256']
            job = self.jobs.setdefault(name, {'name': name, 'status': 'completed', 'report_sha256': digest})
            item = {'name': name, 'report_sha256': digest, 'calibration_id': calibration_id,
                    'selected_original_trigger_ids': ids, 'candidates': rows,
                    'status': 'running' if requests else 'completed', 'active_original_trigger_id': None,
                    'started_utc': W.utc()}
            job['reconstruction'] = item
            if not requests:
                item['finished_utc'] = W.utc()
                self._persist()
                return copy.deepcopy(item)
            return self._launch_reconstruction(job, item, self._reconstruction_selected_work, requests)

    def _launch_reconstruction(self, job, item, worker, request):
        name = job['name']; reservation = 'gegi-candidate-reconstruction-'+name
        self.workflow._active = reservation
        self._reconstruction_running.add(name)
        stop = threading.Event(); self._reconstruction_stops[name] = stop
        self._persist()
        thread = threading.Thread(target=worker, args=(job, item, request, stop), daemon=True, name=reservation)
        try:
            thread.start()
        except RuntimeError:
            self.workflow._active = None
            self._reconstruction_running.discard(name)
            self._reconstruction_stops.pop(name, None)
            item.update(status='failed', error='The reconstruction worker did not start.')
            self._persist()
            raise
        return copy.deepcopy(item)

    def reconstruction_stop(self, name):
        with self.workflow._lock:
            _name(name)
            item = self.jobs.get(name, {}).get('reconstruction')
            W.require(item is not None and item['status'] == 'running' and name in self._reconstruction_stops,
                      'Choose a running interaction reconstruction.')
            self._reconstruction_stops[name].set()
            item['stop_requested'] = True
            self._persist()
            return copy.deepcopy(item)

    def _reconstruction_arguments(self, stage, output_ref):
        if stage == 'native':
            argv = [sys.executable, '-B']
            if Path(sys.executable).name.casefold() in ('pvpython', 'pvpython.exe'):
                argv[1:1] = ['--no-mpi', '--disable-registry']
            return argv + [str(self.root/'tools/gegi_candidate_reconstruction.py'), stage,
                           '--output', str(safe_path(self.root, output_ref))]
        return W.transport_prefix(self.root)+['env', 'OPENBLAS_NUM_THREADS=1', 'OMP_NUM_THREADS=1',
            'python', '-B', '../tools/gegi_candidate_reconstruction.py', stage, '--output', '../'+output_ref]

    def _reconstruction_stages(self, item, recipe, stop, *, group=None):
        import gegi_candidate_reconstruction as reconstruction
        output = safe_path(self.root, item['output'])
        for stage in ('prepare', 'native', 'finalize'):
            result = reconstruction.completed(output, recipe)
            if result is not None:
                return result
            if stop.is_set():
                return None
            if stage == 'prepare' and (output/'native'/'plan.json').is_file():
                continue
            if stage == 'native' and (output/'native'/'RUN_COMPLETE.json').is_file():
                continue
            with self.workflow._lock:
                item['stage'] = stage
                if group is not None:
                    group['stage'] = stage
                self._persist()
            argv = self._reconstruction_arguments(stage, item['output'])
            def spawned(pid, identity):
                with self.workflow._lock:
                    item['driver'] = {'pid': pid, 'identity': identity}
                    if group is not None:
                        group['driver'] = copy.deepcopy(item['driver'])
                    self._persist()
            with (output/'worker.log').open('a', encoding='utf-8') as log:
                outcome = self.analysis_runner(argv, cwd=self.root, env=os.environ.copy(),
                                               on_output=log.write, on_spawn=spawned)
            W.require(outcome['exit_code'] == 0,
                      'Interaction reconstruction stopped with an error. Inspect its saved worker log.')
        result = reconstruction.completed(output, recipe)
        W.require(result is not None, 'The worker did not seal an interaction result.')
        return result

    def _reconstruction_work(self, job, item, recipe, stop):
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None, self.root)
                result = self._reconstruction_stages(item, recipe, stop)
                item['status'] = 'completed' if result is not None else 'stopped'
                if result is not None:
                    item['fit_status'] = result['status']
        except Exception as error:
            item.update(status='failed', error=str(error)[:1200])
        finally:
            self._finish_reconstruction(job['name'], item)

    def _reconstruction_selected_work(self, job, item, requests, stop):
        active = None
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None, self.root)
                for row in item['candidates']:
                    if row['status'] == 'completed':
                        continue
                    if stop.is_set():
                        item['status'] = 'stopped'
                        return
                    active = row
                    with self.workflow._lock:
                        row['status'] = 'running'
                        item['active_original_trigger_id'] = row['original_trigger_id']
                        self._persist()
                    result = self._reconstruction_stages(row, requests[row['original_trigger_id']], stop, group=item)
                    with self.workflow._lock:
                        row['status'] = 'completed' if result is not None else 'stopped'
                        if result is not None:
                            row['fit_status'] = result['status']
                        item['active_original_trigger_id'] = None
                        self._persist()
                    active = None
                    if result is None:
                        item['status'] = 'stopped'
                        return
                item['status'] = 'completed'
        except Exception as error:
            message = str(error)[:1200]
            item.update(status='failed', error=message)
            if active is not None:
                active.update(status='failed', error=message)
        finally:
            item['active_original_trigger_id'] = None
            self._finish_reconstruction(job['name'], item)

    def _finish_reconstruction(self, name, item):
        with self.workflow._lock:
            item['finished_utc'] = W.utc()
            self._persist()
            self._reconstruction_running.discard(name)
            self._reconstruction_stops.pop(name, None)
            if self.workflow._active == 'gegi-candidate-reconstruction-'+name:
                self.workflow._active = None

    def _calibrations(self, *, lateral=False):
        if lateral:
            refs = ['.local/gegi-lateral-calibration.npz', '.local/gegi-reconstruction-v1/gegi-lateral-calibration.npz']
            imports = safe_path(self.root, '.local/gegi-saved-inputs/lateral-calibrations')
        else:
            refs = ['.local/gegi-center-calibration.npz', '.local/gegi-joint-two-site/gegi-center-calibration.npz',
                    '.local/gegi-corrected-center-calibration.npz']
            imports = safe_path(self.root, '.local/gegi-saved-inputs/calibrations')
        if imports.is_dir():
            refs += [p.relative_to(self.root).as_posix() for p in sorted(imports.glob('*.npz'))]
        return [{'id': W.digest({'candidate_calibration': ref}), 'label': ref, 'ref': ref}
                for ref in refs if safe_path(self.root, ref).is_file()]

    def _analysis_view(self, path, report, digest):
        try:
            return self._checked_analysis_view(path, report, digest)
        except W.ControlError:
            raise
        except (EOFError, KeyError, OSError, OverflowError, TypeError, ValueError, zlib.error) as error:
            raise W.ControlError('The saved candidate imaging result is invalid; preserve it for inspection.') from error

    def _checked_analysis_view(self, path, report, digest):
        stamp = path.stat()
        signature = (stamp.st_size, stamp.st_mtime_ns, digest)
        cached = self._analysis_cache.get(path)
        if cached and cached[0] == signature:
            return copy.deepcopy(cached[1])
        raw = path.read_bytes()
        saved = json.loads(gzip.decompress(raw))
        analysis = saved['candidate_analysis']
        grid, model, layers, selection = (saved[key] for key in ('grid', 'model', 'layers', 'selection'))
        W.require(saved['kind'] == PLANE_KIND and analysis['kind'] == ANALYSIS_KIND
                  and saved['input_sha256']['acquisition'] == digest
                  and saved['input_sha256']['candidate_store'] == report['artifacts'][storage.ARCHIVE_NAME]['sha256']
                  and analysis['qualified_counts'] == report['counts']
                  and analysis['storage_counts'] == report['storage_counts']
                  and analysis['source_census'] == report.get('source', {})
                  and analysis['excluded_intervals_ns'] == report.get('excluded_intervals_ns', []),
                  'Saved imaging and acquisition identities or denominators differ.')
        selected_scope = analysis['scope'] == 'explicit_selected_candidates'
        W.require(analysis['scope'] in ('all_two_strip_candidates', 'explicit_analysis_subset', 'explicit_selected_candidates')
                  and type(analysis.get('compatibility', False)) is bool
                  and selection['qualified_triggers'] == report['counts']['qualified_triggers']
                  and selection['qualified_energies'] == report['counts']['qualified_energies']
                  and selection['two_strip_triggers'] == analysis['two_strip_candidates']
                  and all(type(row['original_trigger_id']) is int and row['original_trigger_id'] > 0 for row in saved['triggers'])
                  and len({row['original_trigger_id'] for row in saved['triggers']}) == len(saved['triggers']),
                  'Saved imaging trigger identities or scope differ.')
        if selected_scope:
            denominator = analysis['selected_candidates']
            W.require(type(denominator) is int and denominator > 0 and
                      len(saved['triggers']) == selection['selected_triggers'] == denominator and
                      saved['fit_receipt']['kind'] == 'gegi_selected_candidate_fits_v1' and
                      saved['fit_receipt']['selected_triggers'] == len(saved['fit_receipt']['candidates']) == denominator and
                      analysis['source_two_strip_candidates'] == analysis['two_strip_candidates'] and
                      selection['source_population']['qualified_triggers'] == selection['qualified_triggers'] and
                      selection['source_population']['qualified_energies'] == selection['qualified_energies'] and
                      selection['source_population']['two_strip_triggers'] == selection['two_strip_triggers'],
                      'Selected candidate totals or original source population differ.')
        else:
            denominator = analysis['two_strip_candidates']
            W.require(len(saved['triggers']) == denominator and
                      saved['fit_receipt']['kind'] == 'gegi_candidate_measured_waveform_fits_v1' and
                      saved['fit_receipt']['two_strip_triggers'] == denominator,
                      'Saved waveform fit totals differ from the acquisition scope.')
        position_model = analysis.get('position_model', 'center')
        W.require(position_model in ('center', 'lateral') and saved['fit_receipt'].get('position_model', 'center') == position_model
                  and ('lateral_calibration' in saved['input_sha256']) == (position_model == 'lateral'),
                  'Saved imaging position model and its calibration binding differ.')
        if position_model == 'lateral':
            W.require(analysis['lateral_calibration'] == saved['fit_receipt']['lateral_calibration_bundle']
                      and analysis['lateral_calibration']['archive_sha256'] == saved['input_sha256']['lateral_calibration'],
                      'Saved imaging lateral calibration receipt differs.')
        W.require(selection['clock_live_time_ns'] == report['live_time_ns']
                  and math.isclose(selection['qualified_adc_live_time_ns'], report['live_time_ns'] -
                      math.fsum(hi-lo for lo, hi in report.get('excluded_intervals_ns', [])), abs_tol=1e-6),
                  'Saved imaging unknown-history or live-time denominator differs.')
        ids = analysis['selected_original_trigger_ids']
        W.require(all(type(tid) is int and tid > 0 for tid in ids) and len(ids) == len(set(ids))
                  and set(ids) <= {row['original_trigger_id'] for row in saved['triggers']}
                  and (analysis['scope'] != 'all_two_strip_candidates' or len(ids) == analysis['two_strip_candidates'])
                  and (not selected_scope or ids == sorted(row['original_trigger_id'] for row in saved['triggers'])),
                  'Saved imaging selected trigger IDs differ.')
        nx, ny = len(grid['x_mm']), len(grid['y_mm'])
        W.require(min(nx, ny) >= 2 and _finite(grid['assumed_z_mm']) and _finite(grid['step_mm'])
                  and grid['step_mm'] > 0 and model['plane_prior'] in PLANE_PRIORS,
                  'Invalid saved source-plane grid.')
        for axis in ('x_mm', 'y_mm'):
            W.require(all(_finite(v) for v in grid[axis]) and all(math.isclose(b-a, grid['step_mm'], rel_tol=1e-8)
                      for a, b in zip(grid[axis], grid[axis][1:])), 'Invalid saved source-plane axis.')
        _checked_layers(layers, nx, ny, denominator)
        view = {key: saved[key] for key in ('kind', 'grid', 'model', 'layers', 'selection', 'candidate_analysis', 'input_sha256')}
        view['original_trigger_ids'] = [row['original_trigger_id'] for row in saved['triggers']]
        if selected_scope:
            view['event_contributions'] = [{key: row[key] for key in ('original_trigger_id', 'energy_keV',
                'reconstruction_method', 'projected_mass', 'unresolved_mass', 'hypotheses')} |
                ({'fit_status':row['fit_status']} if 'fit_status' in row else {}) for row in saved['triggers']]
        shared_view = _shared_plane_view(saved, nx, ny, view['original_trigger_ids'])
        if shared_view is not None:
            view['shared_strip_plane'] = shared_view
        view.update(analysis_id=path.name, analysis_sha256=sha256(raw).hexdigest())
        self._analysis_cache[path] = (signature, view)
        return copy.deepcopy(view)

    def _analysis_maps(self, name, report, digest):
        maps = []
        active = self.jobs.get(name, {}).get('analysis')
        for path in sorted(self._directory(name).glob('candidate-imaging*.json.gz')):
            if not MAP_NAME.fullmatch(path.name):
                continue
            if (active and active['status'] == 'running' and active['analysis_id'] == path.name
                    and (name in self._analysis_running or not W.identity_ended(active.get('driver')))):
                continue
            view = self._analysis_view(safe_path(self._directory(name), path.name), report, digest)
            maps.append({key: view[key] for key in ('analysis_id', 'analysis_sha256')} | {
                'scope': view['candidate_analysis']['scope'], 'z_mm': view['grid']['assumed_z_mm'],
                'plane_prior': view['model']['plane_prior'],
                'compatibility': view['candidate_analysis'].get('compatibility', False),
                'position_model': view['candidate_analysis'].get('position_model', 'center'),
                **({'selected_candidates': view['candidate_analysis']['selected_candidates'],
                    'selected_original_trigger_ids': view['candidate_analysis']['selected_original_trigger_ids']}
                   if view['candidate_analysis']['scope'] == 'explicit_selected_candidates' else {}),
                **({'include_shared_strip': True,
                    'shared_analyzed': len(view['shared_strip_plane']['original_trigger_ids']),
                    'shared_total': view['shared_strip_plane']['population']['shared_strip_candidates']}
                   if 'shared_strip_plane' in view else {})})
        return sorted(maps, key=lambda row: (row['scope'] != 'all_two_strip_candidates', row['analysis_id']))

    def analysis_plane(self, name, report_sha256, analysis_id, analysis_sha256):
        W.require(type(analysis_id) is str and MAP_NAME.fullmatch(analysis_id), 'Choose one saved candidate imaging result.')
        _, report, digest = self._database(name, report_sha256)
        view = self._analysis_view(safe_path(self._directory(name), analysis_id), report, digest)
        W.require(view['analysis_sha256'] == analysis_sha256, 'Saved imaging changed. Reopen its saved result.')
        if view['candidate_analysis']['scope'] == 'all_two_strip_candidates' or _selected_geometry(view):
            view['range_options'] = sorted((row for row, _ in self._saved_ranges(name, view)),
                key=lambda row: (not row['current_solver'], not row['profile_background'], -row['radial_points'], row['file']))
        return dict(name=name, report_sha256=digest, **view)

    @staticmethod
    def _range_sources():
        return {name: W.sha(Path(__file__).with_name(name)) for name in RANGE_SOURCES}

    def _read_range(self, path, view):
        raw = path.read_bytes()
        result = json.loads(raw)
        if (result.get('status') != 'complete'
                or result.get('input_sha256') != view['analysis_sha256']
                or result.get('input_bindings') != view['input_sha256']
                or result.get('acquisition_selection') != view['selection']):
            raise ValueError('Range result is incomplete or belongs to a different saved image')
        sources = result['source_sha256']
        stamp = sha256(raw).hexdigest()
        model = result['model']
        ref = path.relative_to(self.root).as_posix()
        common = dict(range_id=W.digest({'candidate_range': ref}), range_sha256=stamp, file=path.name,
                      radial_search_mm=model['radial_search_mm'])
        if _selected_geometry(view):
            import gegi_common_source_range as geom
            ids = view['original_trigger_ids']
            summary = result['geometry']
            current = geom.sources()
            if (result['kind'] != geom.KIND or summary['selected_original_trigger_ids'] != ids
                    or result['interaction_result_bindings'] != view['candidate_analysis']['interaction_result_bindings']
                    or [e['original_trigger_id'] for e in result['events']] != ids
                    or [e['original_trigger_id'] for e in result['events'] if e['status'] == 'unknown']
                       != summary['unknown_original_trigger_ids']
                    or [e['original_trigger_id'] for e in result['events'] if e['status'] != 'unknown']
                       != summary['modeled_original_trigger_ids']
                    or set(current) != set(sources)
                    or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in sources.values())):
                raise ValueError('Common-source geometry does not match the selected interactions.')
            return dict(**common, current_solver=sources == current, profile_background=False,
                        radial_points=len(summary['bands']), common_model=model), result
        if result.get('kind') != RANGE_KIND or set(result.get('fits', {})) != set(RANGE_WINDOWS):
            raise ValueError('Expected a full-acquisition range result')
        if set(sources) != set(RANGE_SOURCES) or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in sources.values()):
            raise ValueError('Range result is missing solver source hashes')
        fit = result['fits']
        original_ids = set(view['original_trigger_ids'])
        for label in RANGE_WINDOWS:
            count = sum(view['layers'][key]['triggers'] for key in RANGE_WINDOWS[1:3]) if label == 'cobalt_both_lines' else view['layers'][label]['triggers']
            row = fit[label]
            if row['status'] == 'conditional_scores_computed':
                ids = row['selected_original_trigger_ids']
                if len(set(ids)) != count or len(ids) != count or not set(ids) <= original_ids or row['accounting']['selected_triggers'] != count:
                    raise ValueError('Range result trigger census differs from its saved energy windows')
            elif row['status'] != 'insufficient_geometry_for_clock_halves' or row['selected_triggers'] != count:
                raise ValueError('Range result status or trigger census differs from its saved energy windows')
        return dict(**common, radial_points=model['radial_points'],
                    profile_background=model.get('background_profiling', False),
                    current_solver=sources == self._range_sources()), result

    def _saved_ranges(self, name, view):
        for directory in (self._directory(name), safe_path(self.root, '.local/gegi-reconstruction-v1')):
            for path in sorted(directory.glob('candidate-range*.json')):
                if not RANGE_NAME.fullmatch(path.name):
                    continue
                try:
                    yield self._read_range(safe_path(directory, path.name), view)
                except (OSError, KeyError, TypeError, ValueError):
                    # Range workers publish progress to separate files before their final result.
                    continue

    def _range_view(self, name, report_sha256, analysis_id, analysis_sha256):
        W.require(type(analysis_id) is str and MAP_NAME.fullmatch(analysis_id), 'Choose a saved candidate map.')
        _, report, digest = self._report(name, report_sha256)
        view = self._analysis_view(safe_path(self._directory(name), analysis_id), report, digest)
        W.require(view['analysis_sha256'] == analysis_sha256 and
                  (view['candidate_analysis']['scope'] == 'all_two_strip_candidates' or _selected_geometry(view)),
                  'Open a full map or a group with at least two sealed interaction results.')
        return view, digest

    def analysis_range(self, name, report_sha256, analysis_id, analysis_sha256, range_id, range_sha256):
        view, digest = self._range_view(name, report_sha256, analysis_id, analysis_sha256)
        for entry, result in self._saved_ranges(name, view):
            if entry['range_id'] == range_id and entry['range_sha256'] == range_sha256:
                return dict(name=name, report_sha256=digest, analysis_id=analysis_id, analysis_sha256=analysis_sha256,
                            range_result=entry, result=result)
        raise ValueError('Choose an available saved range result bound to this map.')

    def run_range(self, name, report_sha256, analysis_id, analysis_sha256, radius_min_mm, radius_max_mm,
                  profile_background=False, *, hypothesis=None, tolerance_deg=None, incident_energies_keV=None):
        W.require(_finite(radius_min_mm) and _finite(radius_max_mm) and 0 < radius_min_mm < radius_max_mm
                  and type(profile_background) is bool, 'Enter a positive increasing range search in mm.')
        view, digest = self._range_view(name, report_sha256, analysis_id, analysis_sha256)
        archive, _, _ = self._database(name, digest)
        directory = archive.parent
        recipe = dict(analysis_id=analysis_id, analysis_sha256=analysis_sha256,
                      report_sha256=digest, source_sha256=self._range_sources(),
                      radius_min_mm=radius_min_mm, radius_max_mm=radius_max_mm, profile_background=profile_background)
        if _selected_geometry(view):
            import gegi_common_source_range as geom
            W.require(not profile_background, 'Geometric constraints have no fitted background fraction.')
            recipe.update(common_model=geom.settings(radius_min_mm, radius_max_mm, tolerance_deg,
                                                      hypothesis, incident_energies_keV),
                          source_sha256=geom.sources())
        else:
            W.require(hypothesis is None and tolerance_deg is None and incident_energies_keV is None,
                      'Choose a selected group of sealed interactions for common-source geometry.')
        with self.workflow._lock:
            for row, result in self._saved_ranges(name, view):
                if row['current_solver'] and self._matching_range(result, recipe):
                    return dict(status='completed', reused=True, **row)
            self.workflow._idle()
            stem = 'candidate-range-' + W.digest(recipe)
            filename = stem + '.json'
            attempt = 1
            while any(safe_path(directory, filename+suffix).exists() for suffix in ('', '.tmp', '.log')):
                attempt += 1
                filename = f'{stem}-attempt{attempt}.json'
            job = self.jobs.setdefault(name, {'name': name, 'status': 'completed', 'report_sha256': digest})
            analysis = dict(status='running', started_utc=W.utc(), range_file=filename, **recipe)
            return self._launch_analysis(job, 'range_analysis', 'range', analysis)

    @staticmethod
    def _matching_range(result, recipe):
        model = result['model']
        if 'common_model' in recipe:
            return (result['source_sha256'] == recipe['source_sha256'] and
                    result['input_sha256'] == recipe['analysis_sha256'] and model == recipe['common_model'])
        return (result['source_sha256'] == recipe['source_sha256']
                and result['input_sha256'] == recipe['analysis_sha256']
                and model.get('background_profiling', False) == recipe['profile_background']
                and model['radial_search_mm'] == [recipe['radius_min_mm'], recipe['radius_max_mm']]
                and (model['radial_points'], model['directional_seeds'], model['optimized_starts'],
                     model['extra_uniform_angle_fraction']) == (49, 192, 6, .25)
                and all(row['fits']['primary']['profile_diagnostic']['score_drop'] == 2. for row in result['fits'].values()
                        if row['status'] == 'conditional_scores_computed'))

    def analysis_contributors(self, name, report_sha256, analysis_id, analysis_sha256, layer, offset=0):
        """Inspect the original orders supporting the selected saved map's brightest cell."""
        from gegi_candidate_records import peak_cell_contributors

        W.require(type(analysis_id) is str and MAP_NAME.fullmatch(analysis_id), 'Choose one saved candidate imaging result.')
        W.require(type(offset) is int and offset >= 0, 'Choose a nonnegative contributor page offset.')
        archive, report, digest = self._database(name, report_sha256)
        path = safe_path(self._directory(name), analysis_id)
        view = self._analysis_view(path, report, digest)
        W.require(view['analysis_sha256'] == analysis_sha256 and layer in view['layers'],
                  'Choose a measured-energy window from the opened candidate map.')
        key = (archive, digest, analysis_sha256, layer)
        cached = self._contributors_cache
        if cached and cached[0] == key:
            result = cached[1]
        else:
            raw = path.read_bytes()
            W.require(sha256(raw).hexdigest() == analysis_sha256, 'Saved imaging changed. Reopen its saved result.')
            result = peak_cell_contributors(json.loads(gzip.decompress(raw)), archive, layer)
            self._contributors_cache = (key, result)
        contributors = result['contributors']
        return dict(name=name, report_sha256=digest, analysis_id=analysis_id, analysis_sha256=analysis_sha256,
                    layer=layer, peak=result['peak'], offset=offset, total=len(contributors), page_size=CONTRIBUTOR_PAGE_SIZE,
                    items=contributors[offset:offset+CONTRIBUTOR_PAGE_SIZE])

    def _selected_interactions(self, report, digest, calibration_sha256, ids, *, input_sha256=None):
        """Find the latest sealed M1 result for each selected original acquisition ID."""
        import gegi_candidate_reconstruction as reconstruction
        parent = safe_path(self.root, reconstruction.OUTPUTS)
        if not parent.is_dir():
            return []
        selected = set(ids); latest = {}
        for run_entry in parent.iterdir():
            run_folder = safe_path(self.root, run_entry.relative_to(self.root).as_posix())
            if not run_folder.is_dir():
                continue
            for entry in run_folder.iterdir():
                output = safe_path(self.root, entry.relative_to(self.root).as_posix())
                if not output.is_dir() or not (output/'COMPLETE.json').is_file():
                    continue
                request = W.read(output/'request.json')
                tid = request['trigger_id']; hashes = request['input_sha256']
                if (tid not in selected or hashes['acquisition'] != digest or
                        hashes['candidate_archive'] != report['artifacts'][storage.ARCHIVE_NAME]['sha256'] or
                        hashes['center_calibration'] != calibration_sha256 or
                        input_sha256 is not None and hashes != input_sha256):
                    continue
                result = reconstruction.completed(output, request)
                W.require(result['original_trigger_id'] == tid and result['input_sha256'] == hashes,
                          'The saved interaction result differs from its sealed original candidate.')
                stamp = (output/'COMPLETE.json').stat().st_mtime_ns
                if tid not in latest or stamp > latest[tid][0]:
                    path = output/reconstruction.RESULT
                    latest[tid] = (stamp, {'original_trigger_id': tid,
                        'ref': path.relative_to(self.root).as_posix(), 'sha256': self._reconstruction_sha(path)})
        return [latest[tid][1] for tid in sorted(latest)]

    def analyze(self, name, report_sha256, calibration_id, z_mm, extent_mm=120., step_mm=4., sigma_deg=5.,
                plane_prior='uniform-area', compatibility=False, lateral_calibration_id=None, include_shared_strip=False,
                selected_original_trigger_ids=None, source_analysis_id=None, source_analysis_sha256=None):
        W.require(all(_finite(v) for v in (z_mm, extent_mm, step_mm, sigma_deg))
                  and extent_mm > 0 and 0 < step_mm <= 2*extent_mm and sigma_deg > 0
                  and plane_prior in PLANE_PRIORS and (plane_prior != 'uniform-solid-angle' or z_mm != 0),
                  'Choose finite plane settings with positive extent, grid spacing and angular width.')
        W.require(type(compatibility) is bool, 'Select whether to record all-electrode fit diagnostics.')
        W.require(type(include_shared_strip) is bool, 'Select whether to add a shared-strip plane.')
        directory, report, digest = self._report(name, report_sha256)
        W.require(report.get('verification', {}).get('status') == 'verified_exact',
                  'Choose a completed acquisition with exact saved-candidate verification.')
        calibration = next((row for row in self._calibrations() if row['id'] == calibration_id), None)
        W.require(calibration is not None, 'Import the separate matching GeGI calibration and refresh the input list.')
        settings = dict(z_mm=z_mm, extent_mm=extent_mm, step_mm=step_mm, sigma_deg=sigma_deg, plane_prior=plane_prior)
        recipe = dict(report_sha256=digest, calibration_sha256=W.sha(safe_path(self.root, calibration['ref'])), **settings)
        subset = selected_original_trigger_ids is not None
        W.require(subset or source_analysis_id is source_analysis_sha256 is None,
                  'Choose explicit original IDs when reusing a source map.')
        if subset:
            import gegi_candidate_subset as selected
            ids = selected_original_trigger_ids
            W.require(type(ids) is list and ids and all(type(tid) is int and tid > 0 for tid in ids) and
                      len(ids) == len(set(ids)), 'Choose distinct positive original candidate IDs.')
            W.require((source_analysis_id is None) == (source_analysis_sha256 is None),
                      'Supply both saved source-map fields, or leave both empty to use sealed interactions.')
            view = None
            if source_analysis_id is not None:
                W.require(type(source_analysis_id) is str and MAP_NAME.fullmatch(source_analysis_id) and
                          type(source_analysis_sha256) is str, 'Open a saved source map before selecting candidates.')
                view = self._analysis_view(safe_path(directory, source_analysis_id), report, digest)
                W.require(view['candidate_analysis']['scope'] != selected.SCOPE,
                          'Choose the original saved acquisition map as the subset source.')
                W.require(view['analysis_sha256'] == source_analysis_sha256,
                          'The source map changed. Reopen its saved result.')
                W.require(view['input_sha256']['calibration'] == recipe['calibration_sha256'],
                          'Choose the center calibration used by the saved source map.')
            W.require(not compatibility and not include_shared_strip and lateral_calibration_id is None,
                      'Selected-candidate maps reuse saved fits; choose their matching center calibration without new fit options.')
            recipe.update(source_analysis_id=source_analysis_id, source_analysis_sha256=source_analysis_sha256,
                selected_original_trigger_ids=sorted(ids),
                interaction_results=self._selected_interactions(report, digest, recipe['calibration_sha256'], ids),
                source_sha256={ref: self._reconstruction_sha(safe_path(self.root, 'tools/'+ref)) for ref in selected.SOURCE_FILES})
            available = {row['original_trigger_id'] for row in recipe['interaction_results']}
            if view is not None:
                available.update(view['original_trigger_ids'])
            W.require(set(ids) <= available,
                      ('Selected IDs need a saved source waveform fit or a completed matching interaction reconstruction.' if view else
                       'Missing sealed matching interaction results for original IDs: '+', '.join(map(str,sorted(set(ids)-available)))+
                       '. Reconstruct interactions for those original IDs, then build the map again.'))
        if compatibility:
            recipe['compatibility'] = True
        if include_shared_strip:
            recipe['include_shared_strip'] = True
        lateral = None
        if lateral_calibration_id is not None:
            lateral = next((row for row in self._calibrations(lateral=True) if row['id'] == lateral_calibration_id), None)
            W.require(lateral is not None, 'Import a matching lateral calibration and refresh the input list.')
            recipe['lateral_calibration_sha256'] = W.sha(safe_path(self.root, lateral['ref']))
        with self.workflow._lock:
            for row in self._analysis_maps(name, report, digest):
                view = self._analysis_view(safe_path(directory, row['analysis_id']), report, digest)
                if _matching_analysis(view, recipe):
                    return {'status': 'completed', 'reused': True, **row}
            self.workflow._idle()
            stem = ('candidate-imaging-selected-' + W.digest(recipe)[:16] if subset else
                    'candidate-imaging-' + W.digest(recipe))
            filename = stem + '.json.gz'
            attempt = 1
            while safe_path(directory, filename).exists() or safe_path(directory, filename+'.log').exists():
                attempt += 1
                filename = stem + '-attempt' + str(attempt) + '.json.gz'
            job = self.jobs.setdefault(name, {'name': name, 'status': 'completed', 'report_sha256': digest})
            analysis = dict(status='running', started_utc=W.utc(), analysis_id=filename,
                            calibration_ref=calibration['ref'], **recipe)
            if subset:
                W.write(safe_path(directory, filename+'.request.json'),
                        dict(recipe, calibration_ref=calibration['ref'], run_ref=directory.relative_to(self.root).as_posix()))
            if lateral is not None:
                analysis['lateral_calibration_ref'] = lateral['ref']
            return self._launch_analysis(job, 'analysis', 'imaging', analysis)

    def _launch_analysis(self, job, key, kind, analysis):
        name = job['name']
        job[key] = analysis
        reservation = f'gegi-candidate-{kind}-{name}'
        self.workflow._active = reservation
        self._analysis_running.add(name)
        self._persist()
        thread = threading.Thread(target=self._analysis_work, args=(job, analysis, reservation, kind), daemon=True, name=reservation)
        try:
            thread.start()
        except RuntimeError:
            self.workflow._active = None
            self._analysis_running.discard(name)
            analysis.update(status='failed', error='The saved analysis worker did not start.')
            self._persist()
            raise
        return copy.deepcopy(analysis)

    @staticmethod
    def _analysis_arguments(analysis, kind, prefix):
        if kind == 'range':
            if 'common_model' in analysis:
                model = analysis['common_model']
                argv = ['../tools/gegi_common_source_range.py', '--imaging', prefix+analysis['analysis_id'],
                        '--imaging-sha256', analysis['analysis_sha256'], '--output', prefix+analysis['range_file'],
                        '--radius-min-mm', str(analysis['radius_min_mm']), '--radius-max-mm', str(analysis['radius_max_mm']),
                        '--hypothesis', model['hypothesis'], '--tolerance-deg', str(model['tolerance_deg'])]
                if model['incident_energies_keV']:
                    argv += ['--incident-keV', *map(str, model['incident_energies_keV'])]
                return argv
            argv = ['../tools/gegi_candidate_range.py', '--imaging', prefix+analysis['analysis_id'],
                    '--output', prefix+analysis['range_file'], '--radius-min-mm', str(analysis['radius_min_mm']),
                    '--radius-max-mm', str(analysis['radius_max_mm'])]
            if analysis['profile_background']:
                argv.append('--profile-background')
            return argv
        if analysis.get('selected_original_trigger_ids') is not None:
            return ['../tools/gegi_candidate_subset.py', '--request', prefix+analysis['analysis_id']+'.request.json',
                    '--output', prefix+analysis['analysis_id']]
        argv = ['../tools/gegi_candidate_imaging.py', '--report', prefix+REPORT_NAME, '--calibration',
                '../'+analysis['calibration_ref'], '--output', prefix+analysis['analysis_id']]
        for key, flag in (('z_mm','--plane-z-mm'),('extent_mm','--extent-mm'),('step_mm','--step-mm'),
                          ('sigma_deg','--sigma-deg'),('plane_prior','--plane-prior')):
            argv += [flag, str(analysis[key])]
        if analysis.get('compatibility'):
            argv.append('--compatibility')
        if analysis.get('include_shared_strip'):
            from gegi_candidate_shared_fit_cache import producer_identity
            cache_key = W.digest({'inputs': {key: analysis.get(key) for key in
                                 ('report_sha256', 'calibration_sha256', 'lateral_calibration_sha256')},
                                 'fit_producers': producer_identity()})
            argv += ['--include-shared-strip', '--shared-fit-cache', prefix+'shared-fits-'+cache_key+'.sqlite']
        if analysis.get('lateral_calibration_ref'):
            argv += ['--position-model', 'lateral', '--lateral-calibration', '../'+analysis['lateral_calibration_ref']]
        return argv

    def _range_receipt(self, name, analysis):
        view, _ = self._range_view(name, analysis['report_sha256'], analysis['analysis_id'], analysis['analysis_sha256'])
        path = safe_path(self._directory(name), analysis['range_file'])
        row, result = self._read_range(path, view)
        W.require(row['current_solver'] and self._matching_range(result, analysis),
                  'The saved range worker changed its imaging identity, settings or solver source version.')
        return row

    def _analysis_work(self, job, analysis, reservation, kind):
        directory = self._directory(job['name'])
        output_name = analysis['analysis_id'] if kind == 'imaging' else analysis['range_file']
        log = safe_path(directory, output_name + '.log')
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None, self.root)
                prefix = '../' + directory.relative_to(self.root).as_posix() + '/'
                argv = W.transport_prefix(self.root) + ['env', 'OPENBLAS_NUM_THREADS=1', 'OMP_NUM_THREADS=1',
                    'python', '-B', *self._analysis_arguments(analysis, kind, prefix)]
                def spawned(pid, identity):
                    with self.workflow._lock:
                        analysis['driver'] = dict(pid=pid, identity=identity)
                        self._persist()
                with log.open('x', encoding='utf-8') as handle:
                    result = self.analysis_runner(argv, cwd=self.root, env=os.environ.copy(), on_output=handle.write, on_spawn=spawned)
                W.require(result['exit_code'] == 0, f'Saved-candidate {kind} analysis failed. Inspect its retained analysis log.')
                if kind == 'range':
                    analysis.update(status='completed', range_result=self._range_receipt(job['name'], analysis))
                else:
                    _, report, digest = self._report(job['name'], analysis['report_sha256'])
                    view = self._analysis_view(safe_path(directory, analysis['analysis_id']), report, digest)
                    W.require(_matching_analysis(view, analysis), 'The imaging worker changed the requested analysis recipe.')
                    analysis.update(status='completed', analysis_sha256=view['analysis_sha256'])
        except Exception as error:
            analysis.update(status='failed', error=str(error)[:1200])
        finally:
            with self.workflow._lock:
                analysis['finished_utc'] = W.utc()
                self._persist()
                self._analysis_running.discard(job['name'])
                if self.workflow._active == reservation:
                    self.workflow._active = None

    def estimate(self, total_parents, activities_bq, positions_mm):
        """Use the small public format reference; never inspect or launch science."""
        W.require(type(total_parents) is int and 1 <= total_parents <= 9007199254740991,
                  'Use a positive exact total decay count no larger than 9007199254740991.')
        W.require(type(activities_bq) in (list, tuple) and len(activities_bq) == 2
                  and all(_finite(v) and v > 0 for v in activities_bq),
                  'Enter finite positive Cs-137 and Co-60 activities in Bq.')
        W.require(type(positions_mm) in (list, tuple) and len(positions_mm) == 2
                  and all(type(p) in (list, tuple) and len(p) == 3 and all(_finite(v) for v in p)
                          for p in positions_mm), 'Enter two finite detector-coordinate positions in mm.')
        import gegi_storage_estimate as estimate
        reference = estimate.load_reference()
        reference_positions = [source.get('source_position_mm', source.get('position_global_mm'))
                               for source in reference['provenance']['sources']]
        W.require([list(p) for p in positions_mm] == reference_positions,
                  'This storage reference uses Cs-137 at (−40, 0, 40) mm and Co-60 at (40, 0, 40) mm. '
                  'A changed source position needs a matching measured reference.')
        return {**estimate.estimate(total_parents, activities_bq, reference=reference),
                'execution_primary_limit': None, 'execution_duration_limit_s': None,
                'new_science_calls': 0}

    def state(self, name):
        directory = self._directory(name)
        with self.workflow._lock:
            self._reconcile_reconstruction(name)
            job = copy.deepcopy(self.jobs.get(name, {'name': name, 'status': 'saved'}))
            active = self.workflow._active == 'gegi-candidates-' + name
        progress = safe_path(directory, 'progress.json')
        if progress.is_file() and not active:
            job['progress'] = W.read(progress)
            if job['progress'].get('status') == 'failed':
                job.update(status='failed', error=job['progress'].get('error', 'Inspect the preserved acquisition failure.'))
        if safe_path(directory, REPORT_NAME).is_file():
            _, report, digest = self._report(name, job.get('report_sha256'))
            status = job['status'] if active else 'failed' if job['status'] == 'failed' else 'completed'
            job.update(status=status, report_sha256=digest, result=report,
                       output=directory.relative_to(self.root).as_posix(), results_available=True)
            if status == 'completed':
                job.pop('error', None)
            job['analysis_maps'] = self._analysis_maps(name, report, digest)
            analysis = job.get('analysis')
            if (analysis and analysis['status'] == 'running' and name not in self._analysis_running
                    and W.identity_ended(analysis.get('driver'))):
                saved = next((row for row in job['analysis_maps'] if row['analysis_id'] == analysis['analysis_id']), None)
                analysis.update(status='completed' if saved else 'failed', finished_utc=W.utc())
                if saved:
                    analysis['analysis_sha256'] = saved['analysis_sha256']
                else:
                    analysis['error'] = 'The previous analysis session ended without a completed map; its evidence is preserved.'
                self.jobs[name]['analysis'] = copy.deepcopy(analysis)
                self._persist()
                if self.workflow._active == 'gegi-candidate-imaging-' + name:
                    self.workflow._active = None
            ranged = job.get('range_analysis')
            if (ranged and ranged['status'] == 'running' and name not in self._analysis_running
                    and W.identity_ended(ranged.get('driver'))):
                try:
                    ranged.update(status='completed', range_result=self._range_receipt(name, ranged))
                except (OSError, KeyError, TypeError, ValueError, W.ControlError):
                    ranged.update(status='failed', error='The previous range-analysis session ended without a matching complete result.')
                ranged['finished_utc'] = W.utc()
                self.jobs[name]['range_analysis'] = copy.deepcopy(ranged)
                self._persist()
                if self.workflow._active == 'gegi-candidate-range-' + name:
                    self.workflow._active = None
        else:
            W.require(name in self.jobs, 'Unknown mixed-source acquisition.')
        job['resumable'] = (not active and job['status'] in ('stopped', 'interrupted', 'failed')
                            and self._resumable(directory))
        job.update(self.workflow.run_trash().eligibility('candidate', name))
        return job

    def candidates(self, name, report_sha256, offset=0):
        W.require(type(offset) is int and offset >= 0, 'Choose a nonnegative candidate page offset.')
        path, report, digest = self._database(name, report_sha256)
        items = storage.list_candidates(path, offset=offset, limit=100)
        return {'kind': KIND, 'name': name, 'report_sha256': digest, 'offset': offset,
                'total': report['storage_counts']['saved_candidates'],
                'items': [{key: item[key] for key in ('trigger_id', 'trigger_time_ns', 'reason', 'card')}
                          for item in items]}

    def event(self, name, report_sha256, trigger_id, contact_id):
        W.require(type(trigger_id) is int and trigger_id > 0 and type(contact_id) is int
                  and contact_id in digital.CONTACT_IDS, 'Choose an original candidate trigger and electrode 1–34.')
        path, _, digest = self._database(name, report_sha256)
        record = storage.load_candidate(path, trigger_id)
        W.require(record['decision'] == 'candidate', 'This rejected trigger has no saved signal context.')
        context = record['context']
        event = stream.replay_readout_context(context)
        W.require(record['readout'] == event, 'Saved fast/slow measurements differ from the exact ADC context.')
        i = contact_id - 1
        codes = context['adc_codes'][i]
        centered = codes * digital._LSB_V - context['acquisition_baseline_v'][i]
        corrected = np.cumsum(centered - stream._ALPHA * np.pad(centered[:-1], (1, 0)))
        fast = digital._moving_average(corrected, pulse._FAST_SAMPLES)
        averaged = digital._moving_average(corrected, pulse._SLOW_RISE)
        slow = averaged - np.pad(averaged, (pulse._SLOW_RISE + pulse._SLOW_GAP, 0))[:len(codes)]
        times = (np.arange(context['first_sample_index'], context['stop_sample_index']) * stream.SAMPLE_PERIOD_NS
                 + context['adc_phase_ns'] - event['trigger_time_ns'])
        return {'kind': KIND, 'name': name, 'report_sha256': digest, 'trigger_id': trigger_id,
                'contact_id': contact_id, 'card': record['card'], 'identities': record['identities'],
                'channel': event['channels'][i], 'event_flags': event['flags'],
                'gates_ns': {'fast_area': digital._PROFILE['fast_area_gate_ns'],
                             'slow_energy': digital._PROFILE['slow_plateau_gate_ns']},
                'trace': {'time_ns': times.tolist(), 'adc_codes': codes.tolist(),
                          'preamp_V': (codes * digital._LSB_V).tolist(),
                          'fast_V': fast.tolist(), 'slow_keV': (slow / pulse._SLOW_GAIN).tolist()},
                'sample_period_ns': stream.SAMPLE_PERIOD_NS,
                'filter_scope': 'Fast voltage uses the saved local pole-zero reference; fast area subtracts its '
                                'recent quiet level. Slow energy uses the 880–980 ns gate and fixed pulser gain.'}

    def start(self, name, primary_count=100, seed=20261120, activities_bq=(185000, 37000),
              positions_mm=((-40, 0, 40), (40, 0, 40)), *, duration_s=None,
              drift_cap_ns=1000., corrected_native=False):
        directory = self._directory(name)
        W.require(_finite(drift_cap_ns) and drift_cap_ns > 1., 'Choose a drift support longer than the 1 ns integration step.')
        W.require(type(corrected_native) is bool, 'Select the native drift method.')
        if duration_s is None:
            W.require(type(primary_count) is int and primary_count > 0,
                      'Choose a positive integer number of new parent decays.')
        else:
            W.require(_finite(duration_s) and duration_s > 0,
                      'Choose a finite positive physical acquisition duration in seconds.')
        W.require(type(seed) is int and 1 <= seed <= 2147483646, 'Use an integer seed from 1 through 2147483646.')
        W.require(type(activities_bq) in (list, tuple) and len(activities_bq) == 2
                  and all(_finite(v) and v > 0 for v in activities_bq), 'Enter positive Cs-137 and Co-60 activities in Bq.')
        W.require(type(positions_mm) in (list, tuple) and len(positions_mm) == 2
                  and all(type(p) in (list, tuple) and len(p) == 3 and all(_finite(v) for v in p)
                          for p in positions_mm), 'Enter each source position as three finite detector coordinates in mm.')
        with self.workflow._lock:
            self.workflow._idle()
            W.require(name not in self.jobs and not directory.exists(), 'Choose a fresh acquisition name; existing data are preserved.')
            directory.mkdir(parents=True, exist_ok=False)
            job = {'name': name, 'status': 'running', 'primary_count': primary_count if duration_s is None else None,
                   'duration_s': duration_s, 'mode': 'count' if duration_s is None else 'duration',
                   'initial_state_policy': STARTUP_POLICY if duration_s is None else STEADY_POLICY, 'seed': seed,
                   'activities_bq': list(activities_bq), 'positions_mm': [list(p) for p in positions_mm],
                   'drift_cap_ns': drift_cap_ns, 'corrected_native': corrected_native,
                   'started_utc': W.utc(), 'output': OUTPUTS + '/' + name}
            self.jobs[name] = job
            return self._launch(job, resume=False)

    def _launch(self, job, *, resume):
        reservation = 'gegi-candidates-' + job['name']
        stop = threading.Event()
        self._stop_events[job['name']] = stop
        job.update(status='running', resumable=False,
                   progress={'status': 'running', 'stage': 'Resuming the saved acquisition' if resume
                             else 'Initializing the shared source acquisition'})
        job.pop('error', None)
        job.pop('finished_utc', None)
        if resume:
            job['resumed_utc'] = W.utc()
        self._persist()
        self.workflow._active = reservation
        thread = threading.Thread(target=self._work, args=(job, reservation, resume, stop),
                                  name=reservation, daemon=True)
        try:
            thread.start()
        except RuntimeError:
            self.workflow._active = None
            self._stop_events.pop(job['name'], None)
            job.update(status='failed', error='The acquisition worker did not start.', finished_utc=W.utc())
            self._persist()
            raise
        return copy.deepcopy(job)

    def stop(self, name):
        self._directory(name)
        with self.workflow._lock:
            job = self.jobs.get(name)
            W.require(job is not None and job['status'] in ('running', 'stop_requested')
                      and self.workflow._active == 'gegi-candidates-' + name,
                      'Choose the running fresh-source acquisition to stop.')
            self._stop_events[name].set()
            job['status'] = 'stop_requested'
            self._persist()
            return copy.deepcopy(job)

    def resume(self, name):
        directory = self._directory(name)
        with self.workflow._lock:
            self.workflow._idle()
            job = self.jobs.get(name)
            W.require(job is not None and job['status'] in ('stopped', 'interrupted', 'failed')
                      and not safe_path(directory, REPORT_NAME).exists() and self._resumable(directory),
                      'Choose an incomplete acquisition with a saved checkpoint to resume.')
            return self._launch(job, resume=True)

    def _work(self, job, reservation, resume, stop):
        directory = self._directory(job['name'])
        try:
            with W.execution_lease(self.root):
                W.verify_dispatch_reservations(None, self.root)
                runner = self.runner
                settings = {}
                for key in ('drift_cap_ns', 'corrected_native'):
                    if key in job:
                        settings[key] = job[key]
                if job.get('duration_s') is None:
                    settings['primary_count'] = job['primary_count']
                else:
                    settings['duration_s'] = job['duration_s']
                if runner is None:
                    from gegi_streaming_acquisition import run
                    runner = run
                    settings.update(resume=resume, stop_requested=stop.is_set,
                                    block_parents=10000 if job.get('duration_s') is not None else 50,
                                    initial_state_policy=job.get('initial_state_policy', STARTUP_POLICY))

                def progress(value):
                    with self.workflow._lock:
                        job['progress'] = {'stage': value} if isinstance(value, str) else value

                result = runner(directory, seed=job['seed'],
                                activities_bq=job['activities_bq'], positions_mm=job['positions_mm'],
                                on_progress=progress, **settings)
                if isinstance(result, dict) and result.get('status') == 'stopped':
                    W.require(result.get('resumable') is True and self._resumable(directory),
                              'The acquisition stopped without a durable checkpoint. Its files are preserved.')
                    outcome = {'status': 'stopped', 'resumable': True, 'results_available': False}
                else:
                    _, _, digest = self._report(job['name'])
                    outcome = {'status': 'completed', 'resumable': False,
                               'report_sha256': digest, 'results_available': True}
        except Exception as error:
            ordinal = 1
            filename = 'worker-error.log'
            while safe_path(directory, filename).exists():
                ordinal += 1
                filename = f'worker-error-{ordinal}.log'
            with safe_path(directory, filename).open('x', encoding='utf-8') as handle:
                handle.write(traceback.format_exc())
            outcome = {'status': 'failed', 'error': str(error)[:1200], 'error_log': filename}
        with self.workflow._lock:
            job.update(finished_utc=W.utc(), **outcome)
            try:
                self._persist()
            finally:
                self._stop_events.pop(job['name'], None)
                if self.workflow._active == reservation:
                    self.workflow._active = None
