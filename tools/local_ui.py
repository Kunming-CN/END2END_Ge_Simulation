"""Session-protected loopback control of the unchanged bounded native backend."""
import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import threading
from urllib.parse import parse_qs, urlsplit
import webbrowser

from local_ui_jobs import BASE, JSON_BYTES, Controller, ControlError, decode_json
from local_ui_gamma_jobs import GammaController
from local_ui_scenarios import checked_scenarios
from local_ui_workflow_jobs import WorkflowController
import scenario_workflow as workflow
from local_ui_jobs import safe_path

ROOT = Path(__file__).resolve().parents[1]
STATE = '.local/local-control-v1'
STATIC = {'/': ('local_workflow.html', 'text/html; charset=utf-8'),
          '/guide.html': ('site_guide.html', 'text/html; charset=utf-8'),
          '/focused_plots.js': ('focused_plots.js', 'text/javascript; charset=utf-8'),
          '/gegi_signal_journey.js': ('gegi_signal_journey.js', 'text/javascript; charset=utf-8'),
          '/local_workflow.js': ('local_workflow.js', 'text/javascript; charset=utf-8'),
          '/local_ui.js': ('local_workflow.js', 'text/javascript; charset=utf-8')}
FILES = {'run.json', 'COMPLETE.json', 'manifest.json', 'worker/report.json',
         'worker/AK02/scalars.jsonl', 'worker/AK02/traces.jsonl',
         'worker/SAP22/scalars.jsonl', 'worker/SAP22/traces.jsonl'}


def saved_model_preview(model_id, root=None):
    """Serve one checked, saved PNG for a catalog ID; no general file access."""
    root = Path(root or ROOT)
    current = workflow.read(safe_path(root, 'models/catalog.json'))
    model = next((m for m in current['detectors'] if m['id'] == model_id), None)
    if model is None:
        raise ValueError('Unknown model')
    published = workflow.read(safe_path(root, 'docs/models/catalog.json'))
    frozen = next((m for m in published['detectors'] if m['id'] == model_id), None)
    if frozen != model:
        raise ValueError('Published model differs from current catalog')
    relative = 'detectors/' + model_id + '/runs/20260922_suite_v3/01_geometry.png'
    manifest = workflow.read(safe_path(root, 'docs/site-manifest.json'))
    item = next((f for f in manifest['files'] if f['path'] == relative), None)
    if item is None:
        raise ValueError('Saved geometry is unavailable')
    body = safe_path(root, 'docs/' + relative).read_bytes()
    if (not body.startswith(b'\x89PNG\r\n\x1a\n') or len(body) != item['bytes'] or
            hashlib.sha256(body).hexdigest() != item['sha256']):
        raise ValueError('Saved geometry differs from publication manifest')
    return body


class SavedGammaUnavailable(RuntimeError):
    pass


class SavedGammaOpenError(RuntimeError):
    pass


def open_saved_gamma_example():
    """Check the fixed completed bundle, then request its existing offline viewer."""
    try:
        from saved_waveform_edges import no_links
        completed_root = no_links(ROOT / '.local/gamma-complete-v1')
        if completed_root.exists():
            # A partial private run is evidence to inspect, never a fallback trigger.
            bundle = no_links(completed_root / 'bundle')
            require_complete = True
        else:
            public_bundle = no_links(ROOT / 'docs/examples/gamma-native')
            if public_bundle.exists():
                bundle = public_bundle
                require_complete = True
            else:
                bundle = no_links(ROOT / '.local/m11d-gamma-showcase-v1/bundle')
                require_complete = False
        # This optional developer/archive route is unavailable in the student
        # runtime package. Never load website tooling until its bundle exists.
        if not bundle.is_dir() or not safe_path(ROOT, 'tools/gamma_publication.py').is_file():
            raise SavedGammaUnavailable('Saved original example is unavailable in this installation')
        from importlib import import_module
        validate_bundle = import_module('gamma_publication').validate_bundle
        data = validate_bundle(bundle)
        counts = data['science']['source']['counts']
        is_complete=data.get('kind')=='saved_gamma_complete_showcase_v1'
        if require_complete and not is_complete:
            raise ValueError('Completed saved example required')
        expected = {'radiation_primaries': 40, 'selected_primaries':40 if is_complete else 6,
                    'unprocessed_primaries':0 if is_complete else 34}
        census = {'radiation_primaries':counts['radiation_primaries'],
                  'selected_primaries':counts['processed_primaries'] if is_complete else counts['selected_primaries'],
                  'unprocessed_primaries':counts['unprocessed_primaries']}
        if any(type(value) is not int for value in census.values()) or census != expected:
            raise ValueError('Unsupported saved example census')
        target = (bundle / 'gamma.html').as_uri()
    except Exception:
        raise SavedGammaUnavailable from None
    try:
        if not webbrowser.open(target):
            raise SavedGammaOpenError
    except Exception:
        raise SavedGammaOpenError from None
    return {'kind': 'saved_gamma_example_open_v1', 'status': 'browser_open_requested',
            'science_calls': 0, 'census': census}


def guarded(root, relative):
    """Reject traversal/reparse components before reads and writes."""
    root = Path(root).absolute()
    bits = relative.replace('\\', '/').split('/')
    if not bits or any(b in ('', '.', '..') or ':' in b for b in bits):
        raise ValueError('Unsafe local path')
    current = root
    for bit in bits:
        current = current / bit
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Reparse paths are not supported')
    if not current.resolve().is_relative_to(root.resolve()):
        raise ValueError('Local path escapes project')
    return current


class ControlAlreadyOpen(RuntimeError):
    pass


@contextmanager
def server_lease(root):
    folder = guarded(root, STATE)
    folder.mkdir(parents=True, exist_ok=True)
    path = guarded(root, STATE + '/server.lock')
    with path.open('a+b') as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b'0'); stream.flush()
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as error:
                raise ControlAlreadyOpen('Local control is already open; use its existing browser window.') from error
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ControlAlreadyOpen('Local control is already open; use its existing browser window.') from error
        try:
            yield folder
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def existing_control_session(root):
    """Verify the locked server's saved loopback session without starting work."""
    try:
        saved = decode_json(guarded(root, STATE + '/server.json').read_text(encoding='utf-8'))
        if (not isinstance(saved, dict) or set(saved) != {'pid', 'url', 'origin'} or
                type(saved['pid']) is not int or saved['pid'] <= 0 or
                not isinstance(saved['origin'], str) or not isinstance(saved['url'], str)):
            raise ValueError('Invalid saved Control session')
        origin = saved['origin']
        parsed = urlsplit(origin)
        port = parsed.port
        if (parsed.scheme != 'http' or parsed.hostname != '127.0.0.1' or
                port is None or not 1 <= port <= 65535 or origin != 'http://127.0.0.1:' + str(port)):
            raise ValueError('Saved Control origin is not loopback')
        session = saved['url']
        token = urlsplit(session).fragment
        if (not token or not token.isascii() or
                any(not (char.isalnum() or char in '-_') for char in token) or
                session != origin + '/#' + token):
            raise ValueError('Invalid saved Control session link')
        connection = HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            connection.request('GET', '/api/state', headers={'X-Control-Token': token})
            response = connection.getresponse()
            body = response.read()
            if response.status != 200:
                raise ValueError('Saved Control session was not accepted')
            state = decode_json(body.decode('utf-8'))
            if (not isinstance(state, dict) or not isinstance(state.get('jobs'), list) or
                    not isinstance(state.get('runs'), list) or 'active' not in state):
                raise ValueError('Saved Control server did not return its state')
        finally:
            connection.close()
        return origin, session
    except (OSError, ValueError, HTTPException) as error:
        raise RuntimeError('Control is already open, but its saved session could not be verified. '
                           'No second server was started.') from error


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, controller, token=None, *, gamma_controller=None, workflow_controller=None):
        super().__init__(('127.0.0.1', port), Handler)
        self.controller = controller
        self.gamma_controller = gamma_controller
        self.workflow_controller = workflow_controller
        self.token = token or secrets.token_urlsafe(32)
        # Separate read-only session capability; never authorizes state or writes.
        # Loopback cookies are not isolated by port. Exact origin/fetch-site guards
        # remain required, and a random name avoids stale-instance collisions.
        self.download_cookie = 'ge_download_' + secrets.token_hex(12)
        self.download_token = secrets.token_urlsafe(32)
        self.gamma_download_cookie = 'ge_gamma_download_' + secrets.token_hex(12)
        self.gamma_download_token = secrets.token_urlsafe(32)
        self.workflow_download_cookie = 'ge_workflow_download_' + secrets.token_hex(12)
        self.workflow_download_token = secrets.token_urlsafe(32)
        self.origin = 'http://127.0.0.1:' + str(self.server_port)
        self.static_root = ROOT / 'tools'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass  # Requests may contain private run identities; no URL/access log.

    def send_data(self, status, body, content_type='application/json; charset=utf-8', filename=None, grant_download=False, grant_gamma_download=False, grant_workflow_download=False):
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header('Connection', 'close')
        if filename:
            self.send_header('Content-Disposition', 'attachment; filename="' + filename + '"')
        if grant_download:
            self.send_header('Set-Cookie', self.server.download_cookie + '=' + self.server.download_token +
                             '; Path=/api/file; HttpOnly; SameSite=Strict')
        if grant_gamma_download:
            self.send_header('Set-Cookie', self.server.gamma_download_cookie + '=' + self.server.gamma_download_token +
                             '; Path=/api/gamma-file; HttpOnly; SameSite=Strict')
        if grant_workflow_download:
            self.send_header('Set-Cookie', self.server.workflow_download_cookie + '=' + self.server.workflow_download_token +
                             '; Path=/api/workflow-file; HttpOnly; SameSite=Strict')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def reject(self, code, message):
        self.send_data(code, {'error': message})

    def authorized(self, write=False, download=False, gamma_download=False, workflow_download=False):
        if self.headers.get('Host') != urlsplit(self.server.origin).netloc:
            self.reject(403, 'Loopback host required'); return False
        origin = self.headers.get('Origin')
        if (write and origin != self.server.origin) or (origin and origin != self.server.origin):
            self.reject(403, 'Same origin required'); return False
        if self.headers.get('Sec-Fetch-Site') in ('cross-site', 'same-site'):
            self.reject(403, 'Same origin required'); return False
        bearer_ok = secrets.compare_digest(self.headers.get('X-Control-Token', '').encode('utf-8'), self.server.token.encode('utf-8'))
        cookie_ok = False
        if (download or gamma_download or workflow_download) and not write and self.headers.get('Sec-Fetch-Site') == 'same-origin':
            try:
                cookie = SimpleCookie(self.headers.get('Cookie', ''))
                name = self.server.workflow_download_cookie if workflow_download else self.server.gamma_download_cookie if gamma_download else self.server.download_cookie
                token = self.server.workflow_download_token if workflow_download else self.server.gamma_download_token if gamma_download else self.server.download_token
                value = cookie.get(name)
                cookie_ok = bool(value) and secrets.compare_digest(value.value.encode('utf-8'), token.encode('utf-8'))
            except CookieError:
                pass
        if not bearer_ok and not cookie_ok:
            self.reject(403, 'Open the session link from Control.cmd'); return False
        return True

    def do_GET(self):
        parts = urlsplit(self.path)
        if self.headers.get('Host') != urlsplit(self.server.origin).netloc:
            return self.reject(403, 'Loopback host required')
        if parts.path in STATIC and not parts.query:
            name, mime = STATIC[parts.path]
            body = (self.server.static_root / name).read_bytes()
            if parts.path == '/guide.html':
                body = body.replace(b'__PAGE_NAVIGATION__', b'')
            return self.send_data(200, body, mime)
        if not self.authorized(download=parts.path == '/api/file', gamma_download=parts.path == '/api/gamma-file', workflow_download=parts.path in ('/api/workflow-file','/api/workflow-file/plots','/api/workflow-file/focus')):
            return
        try:
            if parts.path == '/api/model-preview':
                query = parse_qs(parts.query, strict_parsing=True)
                if (parts.fragment or set(query) != {'model'} or
                        any(len(v) != 1 for v in query.values())):
                    raise ValueError('Invalid saved model preview request')
                try:
                    body = saved_model_preview(query['model'][0])
                except Exception:
                    return self.reject(503, 'Saved geometry preview is unavailable. Open the public saved geometry.')
                return self.send_data(200, body, 'image/png')
            if parts.path == '/api/workflow/result-options':
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if (parts.fragment or set(query)!={'name'} or any(len(v)!=1 for v in query.values()) or
                        self.server.workflow_controller is None):
                    raise ValueError('Invalid saved result options request')
                name=query['name'][0]
                workflow.run_path(name,self.server.controller.root)
                return self.send_data(200,self.server.workflow_controller.result_options(name))
            if parts.path == '/api/workflow/gegi-saved/options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Invalid saved GeGI input inventory request')
                return self.send_data(200,self.server.workflow_controller.gegi_saved_options())
            if parts.path == '/api/workflow/trash':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Invalid recycle-bin inventory request')
                return self.send_data(200, self.server.workflow_controller.run_trash().snapshot())
            if parts.path == '/api/workflow/gegi-studies/observations/comparisons':
                from gegi_observation_evidence import comparisons
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Choose the held-out observation comparison route')
                return self.send_data(200,comparisons(self.server.workflow_controller.root))
            if parts.path == '/api/workflow/gegi-studies/observations/patterns':
                from gegi_observation_control import measured_patterns
                query = parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if (parts.fragment or self.server.workflow_controller is None or set(query)!={'id'}
                        or len(query['id'])!=1):
                    raise ValueError('Choose one saved observation with measured patterns.')
                data = measured_patterns(self.server.workflow_controller.root,query['id'][0])
                return self.send_data(200,workflow.encoded(data),filename='three-view-patterns.json')
            if parts.path == '/api/workflow/gegi-studies/observations':
                from gegi_observation_evidence import options,reopen
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if parts.fragment or self.server.workflow_controller is None or (query and
                        (set(query)!={'id'} or len(query['id'])!=1)):
                    raise ValueError('Select a saved three-view observation')
                root=self.server.workflow_controller.root
                return self.send_data(200,reopen(root,query['id'][0]) if query else options(root))
            if parts.path == '/api/workflow/gegi-studies/options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Choose the source-study inventory route')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().options())
            if parts.path == '/api/workflow/gegi-studies/configuration-options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Choose the source-study configuration inventory route')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().configuration_options())
            if parts.path == '/api/workflow/gegi-studies/preparation-options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Choose the source-study preparation inventory route')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().preparation_options())
            if parts.path == '/api/workflow/gegi-studies/parent-source-options':
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if parts.fragment or set(query)!={'name'} or len(query['name'])!=1 or self.server.workflow_controller is None:
                    raise ValueError('Choose the registered study for complete-parent source inputs')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().parent_source_options(query['name'][0]))
            if parts.path == '/api/workflow/gegi-studies/population-position-options':
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if parts.fragment or set(query)!={'name'} or len(query['name'])!=1 or self.server.workflow_controller is None:
                    raise ValueError('Choose one registered joint population study')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().population_position_options(query['name'][0]))
            if parts.path == '/api/workflow/gegi-studies/background-case-options':
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if parts.fragment or set(query)!={'name'} or len(query['name'])!=1 or self.server.workflow_controller is None:
                    raise ValueError('Choose the registered source study for saved background cases')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().background_case_options(query['name'][0]))
            if parts.path in ('/api/workflow/gegi-studies/state','/api/workflow/gegi-studies/results'):
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if parts.fragment or set(query)!={'name'} or len(query['name'])!=1 or self.server.workflow_controller is None:
                    raise ValueError('Choose one registered source study')
                control=self.server.workflow_controller.gegi_studies()
                method=control.results if parts.path.endswith('/results') else control.state
                return self.send_data(200,method(query['name'][0]))
            if parts.path == '/api/workflow/gegi-candidates/options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Invalid mixed-source acquisition inventory request')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().options())
            if parts.path == '/api/workflow/gegi-candidates/estimate':
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                keys = {'total_parents', 'activity_a_bq', 'activity_b_bq', 'a_x', 'a_y', 'a_z', 'b_x', 'b_y', 'b_z'}
                if (parts.fragment or set(query) != keys or any(len(v) != 1 for v in query.values())
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose a total planning count and both source activities and positions')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().estimate(
                    int(query['total_parents'][0]), [float(query['activity_'+source+'_bq'][0]) for source in ('a', 'b')],
                    [[float(query[source+'_'+axis][0]) for axis in ('x', 'y', 'z')] for source in ('a', 'b')]))
            if parts.path == '/api/workflow/gegi-candidates/reconstruction':
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                fields = {'name', 'report_sha256', 'trigger_id', 'calibration_id'}
                if (parts.fragment or set(query) != fields or any(len(v) != 1 for v in query.values())
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose a saved acquisition, original trigger ID and matching calibration')
                data = {key: values[0] for key, values in query.items()}
                data['trigger_id'] = int(data['trigger_id'])
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().reconstruction(**data))
            if parts.path in ('/api/workflow/gegi-candidates/plane', '/api/workflow/gegi-candidates/contributors',
                              '/api/workflow/gegi-candidates/range'):
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                keys = {'name', 'report_sha256', 'analysis_id', 'analysis_sha256'}
                contributors = parts.path.endswith('/contributors')
                ranged = parts.path.endswith('/range')
                if contributors:
                    keys |= {'layer', 'offset'}
                if ranged:
                    keys |= {'range_id', 'range_sha256'}
                if (parts.fragment or set(query) != keys
                        or any(len(v) != 1 for v in query.values()) or self.server.workflow_controller is None):
                    raise ValueError('Choose one saved candidate analysis and its acquisition identity')
                control = self.server.workflow_controller.gegi_candidates()
                args = {key: value[0] for key, value in query.items()}
                if contributors:
                    args['offset'] = int(args['offset'])
                    return self.send_data(200, control.analysis_contributors(**args))
                if ranged:
                    return self.send_data(200, control.analysis_range(**args))
                return self.send_data(200, control.analysis_plane(**args))
            if parts.path in ('/api/workflow/gegi-candidates/state', '/api/workflow/gegi-candidates/list',
                              '/api/workflow/gegi-candidates/event'):
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                keys = ({'name'} if parts.path.endswith('/state') else
                        {'name', 'report_sha256', 'offset'} if parts.path.endswith('/list') else
                        {'name', 'report_sha256', 'trigger_id', 'contact_id'})
                if (parts.fragment or set(query) != keys or any(len(v) != 1 for v in query.values())
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose one saved mixed-source acquisition and its original candidate')
                control = self.server.workflow_controller.gegi_candidates()
                if parts.path.endswith('/state'):
                    return self.send_data(200, control.state(query['name'][0]))
                if parts.path.endswith('/list'):
                    return self.send_data(200, control.candidates(query['name'][0], query['report_sha256'][0],
                                                                  int(query['offset'][0])))
                return self.send_data(200, control.event(query['name'][0], query['report_sha256'][0],
                                                       int(query['trigger_id'][0]), int(query['contact_id'][0])))
            if parts.path == '/api/workflow/gegi-dual/options':
                if parts.query or parts.fragment or self.server.workflow_controller is None:
                    raise ValueError('Invalid GeGI source library request')
                return self.send_data(200, self.server.workflow_controller.gegi_dual_source().options())
            if parts.path == '/api/workflow/gegi-dual/state':
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                if parts.fragment or set(query) != {'name'} or len(query['name']) != 1 or self.server.workflow_controller is None:
                    raise ValueError('Choose one saved dual-source acquisition')
                return self.send_data(200, self.server.workflow_controller.gegi_dual_source().state(query['name'][0]))
            if parts.path == '/api/workflow/gegi-dual/plane':
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                required = {'name', 'report_sha256'}
                if (parts.fragment or not required <= query.keys() <= required | {'prior'}
                        or any(len(v) != 1 for v in query.values()) or self.server.workflow_controller is None):
                    raise ValueError('Choose one opened dual-source acquisition')
                control = self.server.workflow_controller.gegi_dual_source()
                return self.send_data(200, control.measured_plane(query['name'][0], query['report_sha256'][0],
                                                                 query['prior'][0] if 'prior' in query else None))
            if parts.path == '/api/workflow/gegi-dual/pixel-energy':
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                required, optional = {'name', 'report_sha256'}, {'min_kev', 'max_kev', 'x', 'y'}
                if (parts.fragment or self.server.workflow_controller is None or not required <= query.keys()
                        or query.keys() - required - optional or any(len(v) != 1 for v in query.values())
                        or ('min_kev' in query) != ('max_kev' in query) or ('x' in query) != ('y' in query)):
                    raise ValueError('Choose a saved acquisition and supply both bounds or both strip numbers')
                window = (float(query['min_kev'][0]), float(query['max_kev'][0])) if 'min_kev' in query else None
                pixel = (int(query['x'][0]), int(query['y'][0])) if 'x' in query else None
                control = self.server.workflow_controller.gegi_dual_source()
                return self.send_data(200, control.pixel_energy(query['name'][0], query['report_sha256'][0], window, pixel))
            if parts.path in ('/api/workflow/gegi-dual/single-pixel', '/api/workflow/gegi-dual/two-strip',
                              '/api/workflow/gegi-dual/acquisition-trigger'):
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                if (parts.fragment or set(query) != {'name', 'report_sha256', 'ordinal'}
                        or any(len(values) != 1 for values in query.values()) or self.server.workflow_controller is None):
                    raise ValueError('Choose one trigger from the opened acquisition')
                control = self.server.workflow_controller.gegi_dual_source()
                return self.send_data(200, control.selected_trigger(query['name'][0], query['report_sha256'][0],
                                                                    query['ordinal'][0], parts.path.rsplit('/', 1)[1]))
            if parts.path in ('/api/workflow/gegi-dual/two-strip-adc', '/api/workflow/gegi-dual/two-strip-activity'):
                query = parse_qs(parts.query, strict_parsing=True, keep_blank_values=True)
                keys = ('name', 'report_sha256', 'ordinal')
                if parts.path.endswith('/two-strip-adc'):
                    keys += ('contact_id',)
                if (parts.fragment or set(query) != set(keys) or any(len(v) != 1 for v in query.values())
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose one two-strip trigger and one of its strips')
                control = self.server.workflow_controller.gegi_dual_source()
                return self.send_data(200, control.two_strip_adc(*(query[key][0] for key in keys)))
            if parts.path in ('/api/workflow/gegi-saved/state','/api/workflow/gegi-saved/file','/api/workflow/gegi-saved/results'):
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                keys={'name','file'} if parts.path.endswith('/file') else {'name'}
                if parts.fragment or set(query)!=keys or any(len(v)!=1 for v in query.values()) or self.server.workflow_controller is None:
                    raise ValueError('Invalid saved GeGI derivative request')
                workflow.run_path(query['name'][0])
                if 'file' in keys:
                    body=self.server.workflow_controller.gegi_saved_artifact(query['name'][0],query['file'][0])
                    return self.send_data(200,body,'application/json; charset=utf-8')
                if parts.path.endswith('/results'):
                    return self.send_data(200,self.server.workflow_controller.gegi_saved_results(query['name'][0]))
                return self.send_data(200,self.server.workflow_controller.gegi_saved_state(query['name'][0]))
            if parts.path == '/api/workflow/gegi-results':
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if (parts.fragment or set(query)!={'name'} or any(len(v)!=1 for v in query.values()) or
                        self.server.workflow_controller is None):
                    raise ValueError('Invalid saved GeGI results request')
                workflow.run_path(query['name'][0],self.server.controller.root)
                return self.send_data(200,self.server.workflow_controller.gegi_results(query['name'][0]))
            if parts.path in ('/api/workflow/gegi-summary','/api/workflow/gegi-event','/api/workflow/gegi-imaging','/api/workflow/gegi-digital'):
                import re
                part=parts.path.rsplit('-',1)[1]
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                required={'name','event'} if part in ('event','digital') else {'name'}
                if part=='digital':required.add('results_sha256')
                if (parts.fragment or not required<=set(query) or
                        not set(query)<=required|{'derivative','results_sha256'} or
                        any(len(v)!=1 for v in query.values()) or self.server.workflow_controller is None):
                    raise ValueError('Invalid bounded GeGI result request')
                values={k:v[0] for k,v in query.items()}
                workflow.run_path(values['name'],self.server.controller.root)
                if 'derivative' in values:workflow.run_path(values['derivative'],self.server.controller.root)
                if 'results_sha256' in values and not re.fullmatch('[0-9a-f]{64}',values['results_sha256']):
                    raise ValueError('Invalid expected GeGI result SHA256')
                event=values.get('event')
                if event is not None and (not re.fullmatch(r'0|[1-9][0-9]{0,15}',event) or int(event)>9007199254740991):
                    raise ValueError('Invalid original GeGI event ID')
                return self.send_data(200,self.server.workflow_controller.gegi_browse(values['name'],part,
                    event_id=int(event) if event is not None else None,derivative=values.get('derivative'),
                    results_sha256=values.get('results_sha256')))
            if parts.path in ('/api/workflow/features','/api/workflow/acquisition'):
                import re
                acquisition=parts.path.endswith('/acquisition')
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if (parts.fragment or set(query) not in ({'name','primary'},{'name','primary','group'}) or
                        any(len(v)!=1 for v in query.values()) or self.server.workflow_controller is None):
                    raise ValueError('Invalid exact saved derivative request')
                values={k:v[0] for k,v in query.items()}
                for key in ('primary','group'):
                    if key in values and (not re.fullmatch(r'0|[1-9][0-9]{0,15}',values[key]) or int(values[key])>9007199254740991):
                        raise ValueError('Invalid exact saved derivative identity')
                workflow.run_path(values['name'],self.server.controller.root)
                method=self.server.workflow_controller.acquisition if acquisition else self.server.workflow_controller.features
                return self.send_data(200,method(
                    values['name'],int(values['primary']),int(values['group']) if 'group' in values else None))
            if parts.path in ('/api/workflow/events','/api/workflow/batch-waveforms'):
                import re
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                waveform=parts.path.endswith('/batch-waveforms')
                keys={'name','batch','primary','group'} if waveform else {'name','batch','offset','limit'}
                if parts.fragment or set(query)!=keys or any(len(v)!=1 for v in query.values()) or self.server.workflow_controller is None:
                    raise ValueError('Invalid exact batch event request')
                values={k:v[0] for k,v in query.items()}
                for key in ('batch','primary') if waveform else ('batch','offset','limit'):
                    if not re.fullmatch(r'0|[1-9][0-9]{0,15}',values[key]) or int(values[key])>9007199254740991:
                        raise ValueError('Invalid exact batch event identity')
                if waveform:
                    group=values['group']
                    if group!='none' and (not re.fullmatch(r'0|[1-9][0-9]{0,15}',group) or int(group)>9007199254740991):
                        raise ValueError('Invalid exact pulse-group identity')
                    return self.send_data(200,self.server.workflow_controller.batch_waveforms(
                        values['name'],int(values['batch']),int(values['primary']),None if group=='none' else int(group)))
                if not 1<=int(values['limit'])<=100:raise ValueError('Event page limit must be 1..100')
                return self.send_data(200,self.server.workflow_controller.event_page(
                    values['name'],int(values['batch']),int(values['offset']),int(values['limit'])))
            if parts.path in ('/api/workflow-file/plots','/api/workflow-file/focus'):
                import re
                if parts.fragment:raise ValueError('Invalid waveform artifact fragment')
                query=parse_qs(parts.query,strict_parsing=True)
                if set(query)!={'name','primary','group'} or any(len(v)!=1 for v in query.values()) or self.server.workflow_controller is None:
                    raise ValueError('Invalid exact waveform request')
                primary=query['primary'][0];group=query['group'][0]
                if not re.fullmatch(r'0|[1-9]\d{0,9}',primary) or not (group=='none' or re.fullmatch(r'0|[1-9]\d{0,9}',group)):
                    raise ValueError('Invalid exact waveform identity')
                if int(primary)>2147483646 or group!='none' and int(group)>2147483646:
                    raise ValueError('Invalid exact waveform identity')
                project=self.server.workflow_controller.focused_waveforms if parts.path.endswith('/focus') else self.server.workflow_controller.waveforms
                return self.send_data(200,project(
                    query['name'][0],int(primary),None if group=='none' else int(group)))
            if parts.path in ('/api/workflow/catalog','/api/workflow/setup','/api/workflow/state'):
                if self.path!=parts.path:return self.reject(404,'Unknown workflow route')
                if self.server.workflow_controller is None:
                    return self.reject(503, 'Workflow control is unavailable')
                method = {'/api/workflow/catalog': lambda: workflow.catalog(),
                          '/api/workflow/setup': self.server.workflow_controller.setup,
                          '/api/workflow/state': self.server.workflow_controller.snapshot}[parts.path]
                return self.send_data(200, method(),grant_workflow_download=True)
            if parts.path == '/api/workflow-file':
                if parts.fragment:raise ValueError('Invalid workflow artifact fragment')
                query=parse_qs(parts.query,strict_parsing=True,keep_blank_values=True)
                if (set(query) not in ({'name','file'},{'name','file','download'}) or
                        any(len(v)!=1 for v in query.values()) or
                        'download' in query and query['download']!=['1'] or self.server.workflow_controller is None):
                    raise ValueError('Invalid workflow artifact request')
                raw_download=query.get('download')==['1']
                body,mime=self.server.workflow_controller.artifact(query['name'][0],query['file'][0])
                if mime.startswith('text/html') and not raw_download:
                    # Viewing derives navigation; download=1 preserves verified original bytes.
                    import posixpath
                    import re
                    from urllib.parse import urlencode
                    base=posixpath.dirname(query['file'][0])
                    def link(match):
                        ref=match.group(2)
                        if ':' in ref or ref.startswith(('/', '#')):
                            return match.group(0)
                        target=posixpath.normpath(posixpath.join(base,ref))
                        return 'href='+match.group(1)+'/api/workflow-file?'+urlencode({'name':query['name'][0],'file':target})+match.group(1)
                    document=re.sub(r'href=([\'\"])([^\'\"]+)\1',link,body.decode('utf-8'))
                    document=re.sub(r'<details><summary>Event (\d+) / group (\d+|nothing)</summary>',
                        lambda m:'<details id="event-'+m[1]+'-group-'+('none' if m[2]=='nothing' else m[2])+'"><summary>Event '+m[1]+' / group '+m[2]+'</summary>',document)
                    body=document.encode('utf-8')
                return self.send_data(200,body,mime)
            if self.path == '/api/scenarios':
                try:
                    return self.send_data(200, checked_scenarios())
                except Exception:
                    return self.reject(503, 'Scenario configuration preview is unavailable')
            if self.path == '/api/state':
                state = self.server.controller.snapshot()
                if self.server.gamma_controller is not None:
                    state['gamma'] = self.server.gamma_controller.snapshot()
                return self.send_data(200, state, grant_download=True)
            if parts.path == '/api/gamma-file':
                if parts.fragment:
                    raise ValueError('Invalid Gamma result request')
                query = parse_qs(parts.query, strict_parsing=True)
                if set(query) != {'job_id', 'file'} or any(len(v) != 1 for v in query.values()) or self.server.gamma_controller is None:
                    raise ValueError('Invalid Gamma result request')
                body, filename = self.server.gamma_controller.download(query['job_id'][0], query['file'][0])
                return self.send_data(200, body, 'application/octet-stream', filename)
            if parts.path == '/api/file':
                query = parse_qs(parts.query, strict_parsing=True)
                if set(query) != {'name', 'file'} or any(len(v) != 1 for v in query.values()):
                    raise ValueError('Invalid result request')
                name, artifact = query['name'][0], query['file'][0]
                # Only controller-owned, terminal verified runs are downloadable.
                jobs = self.server.controller.snapshot()['jobs']
                job = next((j for j in jobs if j['name'] == name and j['status'] in ('completed', 'completed_with_native_failures')), None)
                if not job or not job.get('complete_sha256'):
                    raise ValueError('Only verified results from this control session are available')
                if artifact not in FILES:
                    raise ValueError('Unsupported result file')
                import re
                if not re.fullmatch('[A-Za-z0-9_-]{1,24}', name):
                    raise ValueError('Invalid run name')
                path = guarded(self.server.controller.root, BASE + '/' + name + '/' + artifact)
                if path.stat().st_size > 8 * 1024 * 1024:
                    raise ValueError('Result exceeds bounded download size')
                complete_bytes = guarded(self.server.controller.root, BASE + '/' + name + '/COMPLETE.json').read_bytes()
                if hashlib.sha256(complete_bytes).hexdigest() != job['complete_sha256']:
                    raise ValueError('Completed result receipt changed; download refused')
                complete = json.loads(complete_bytes)
                body = path.read_bytes()
                stamp = complete['artifacts'].get(artifact)
                expected_hash = (job['complete_sha256'] if artifact == 'COMPLETE.json' else
                    complete['manifest_sha256'] if artifact == 'manifest.json' else stamp['sha256'] if stamp else None)
                if not expected_hash or hashlib.sha256(body).hexdigest() != expected_hash or (stamp and len(body) != stamp['bytes']):
                    raise ValueError('Completed artifact changed; download refused')
                return self.send_data(200, body, 'application/octet-stream', name + '-' + artifact.replace('/', '-'))
            return self.reject(404, 'Unknown local route')
        except (ValueError, OSError, ControlError) as error:
            return self.reject(400, str(error) if isinstance(error, (ValueError, ControlError)) else 'Result file is unavailable')

    def do_POST(self):
        if not self.authorized(write=True):
            return
        try:
            if self.headers.get('Content-Type') != 'application/json':
                raise ValueError('JSON request required')
            if self.headers.get('Transfer-Encoding'):
                raise ValueError('Chunked requests are not supported')
            size = int(self.headers.get('Content-Length', '-1'))
            route = '/api/workflow/gegi-studies/observations'
            observation = self.path in (route,route+'/paired',route+'/cascade',route+'/stream',
                                        route+'/prediction',route+'/spatial',route+'/mixed',route+'/matched')
            limit = JSON_BYTES if observation else 4096
            if not 1 <= size <= limit:
                raise ValueError(f'Request size must be 1..{limit} bytes')
            data = decode_json(self.rfile.read(size).decode('utf-8'))
            if observation:
                from gegi_observation_control import analyze
                if self.server.workflow_controller is None:
                    raise ValueError('Workflow control is unavailable')
                method = 'marginal' if self.path==route else self.path.rsplit('/',1)[1]
                return self.send_data(200,analyze(self.server.workflow_controller.gegi_studies(),data,method))
            if self.path in ('/api/workflow/trash', '/api/workflow/trash/restore', '/api/workflow/trash/empty'):
                if type(data) is not dict or self.server.workflow_controller is None:
                    raise ValueError('Choose a run or an existing recycle-bin entry')
                trash = self.server.workflow_controller.run_trash()
                if self.path == '/api/workflow/trash':
                    if set(data) != {'kind', 'name'} or type(data['kind']) is not str or type(data['name']) is not str:
                        raise ValueError('Choose the run kind and name')
                    return self.send_data(200, trash.move(**data))
                if self.path.endswith('/restore'):
                    if set(data) != {'id'}:
                        raise ValueError('Choose one recycle-bin entry')
                    return self.send_data(200, trash.restore(data['id']))
                if set(data) != {'ids', 'confirmation'}:
                    raise ValueError('Confirm the explicitly selected recycle-bin entries')
                return self.send_data(200, trash.empty(**data))
            if self.path == '/api/workflow/gegi-studies/source-holdout':
                if type(data) is not dict or set(data)!={'name','declaration_ref'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a study name and a saved holdout declaration')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().source_holdout(**data))
            if self.path == '/api/workflow/gegi-studies/register':
                if type(data) is not dict or set(data)!={'name','manifest_ref'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a saved study name and prepared manifest reference')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().register(**data))
            if self.path == '/api/workflow/gegi-studies/import-model':
                if type(data) is not dict or set(data)!={'bundle_ref'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the project-relative downloaded source-model ZIP path')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().import_model(**data))
            if self.path == '/api/workflow/gegi-studies/compose-model':
                if type(data) is not dict or set(data)!={'name','cs_profile_id','co_profile_id','photon_weights'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the two registered source profiles and enter the three emitted-photon weights')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().compose_model(**data))
            if self.path == '/api/workflow/gegi-studies/mix-saved':
                if type(data) is not dict or set(data)!={'name','source_study','photon_weights'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the saved source study and enter every component photon weight')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().mix_saved(**data))
            if self.path == '/api/workflow/gegi-studies/incident-source':
                if type(data) is not dict or set(data)!={'name','source_study'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the registered incident study and a separate output name')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().incident_source(**data))
            if self.path == '/api/workflow/gegi-studies/finite-source':
                if (type(data) is not dict or self.server.workflow_controller is None or
                    set(data)!={'name','source_study','independent_study','conditioned_prior'} or
                    not all(type(data[k]) is str for k in ('name','source_study','independent_study')) or
                    type(data['conditioned_prior']) is not dict):
                    raise ValueError('Choose two saved studies and supply the conditioned prior and credible mass.')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().finite_source(**data))
            if self.path == '/api/workflow/gegi-studies/independent-saved':
                if type(data) is not dict or set(data)!={'name','source_study','model_kind'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a saved spatial mixture, a new analysis name and the explicit isolated-photon model')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().independent_saved(**data))
            if self.path == '/api/workflow/gegi-studies/population-position':
                if (type(data) is not dict or self.server.workflow_controller is None or
                    set(data)-{'numerical_coupling','joint_rate_masses','library_sampling_law','co_located_sources',
                               'deposit_coincidences','readout_timing','known_position'}!=
                        {'name','source_study','family_id','positions','anchor_admission','conditioned_prior'} or
                    not all(type(data[k]) is str for k in ('name','source_study','family_id')) or
                    type(data['positions']) is not list):
                    raise ValueError('Choose the designated family and its registered position alternatives')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().population_position(**data))
            if self.path == '/api/workflow/gegi-studies/population-rate-selection':
                if (type(data) is not dict or self.server.workflow_controller is None or
                    set(data)!={'name','source_study','pair'} or not all(type(x) is str and x for x in data.values())):
                    raise ValueError('Choose an existing rate profile paired with a registered projected selection')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().population_rate_selection(**data))
            if self.path == '/api/workflow/gegi-studies/mixed-rates':
                if (type(data) is not dict or self.server.workflow_controller is None or
                    set(data)-{'background_prior'}!={'name','source_study','source_sha256','activity_grid'} or
                    not all(type(data[k]) is str for k in ('name','source_study','source_sha256')) or
                    type(data['activity_grid']) is not list):
                    raise ValueError('Choose the saved joint population and supply the finite rate grid.')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().mixed_rates(**data))
            if self.path == '/api/workflow/gegi-studies/fraction-profile':
                if type(data) is not dict or set(data)!={'name','source_study','component_ids','fractions'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the saved single-photon model, ordered components and explicit fraction grid')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().fraction_profile(**data))
            if self.path == '/api/workflow/gegi-studies/parent-source-mixture':
                if type(data) is not dict or set(data)!={'name','source_study','components'} or self.server.workflow_controller is None:
                    raise ValueError('Choose registered complete-parent sources and positive initial-parent prior weights')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().parent_source_mixture(**data))
            if self.path == '/api/workflow/gegi-studies/background-mixture':
                if type(data) is not dict or set(data)!={'name','source_study','cases'} or self.server.workflow_controller is None:
                    raise ValueError('Choose registered saved background cases and explicit positive prior weights')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().background_mixture(**data))
            if self.path == '/api/workflow/gegi-studies/configure':
                if type(data) is not dict or set(data)!={'name','acquisition_name','report_sha256','prepared_id'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a study name, completed acquisition and its prepared source configuration')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().configure(**data))
            if self.path == '/api/workflow/gegi-studies/prepare':
                fields={'name','acquisition_name','report_sha256','calibration_id','model_profile_id',
                        'original_trigger_ids','source_points','samples_per_stratum','seed_base','noise_draws'}
                if type(data) is not dict or not fields <= set(data) <= fields | {'energy_refinement_steps', 'native_refinement_steps'} or self.server.workflow_controller is None:
                    raise ValueError('Choose the acquisition, matching calibration, original IDs, source model/point and declared sampling settings')
                return self.send_data(200,self.server.workflow_controller.gegi_studies().prepare(**data))
            if self.path in ('/api/workflow/gegi-studies/start','/api/workflow/gegi-studies/stop','/api/workflow/gegi-studies/resume',
                             '/api/workflow/gegi-studies/archive','/api/workflow/gegi-studies/restore'):
                if type(data) is not dict or set(data)!={'name'} or type(data['name']) is not str or self.server.workflow_controller is None:
                    raise ValueError('Choose one registered source study')
                control=self.server.workflow_controller.gegi_studies()
                method={'start':control.start,'stop':control.stop,'resume':control.resume,
                        'archive':control.archive,'restore':control.restore}[self.path.rsplit('/',1)[1]]
                return self.send_data(200,method(data['name']))
            if self.path == '/api/workflow/gegi-candidates/analyze':
                fields = {'name', 'report_sha256', 'calibration_id', 'z_mm', 'extent_mm', 'step_mm', 'sigma_deg', 'plane_prior'}
                if (type(data) is not dict or not fields <= set(data) <= fields | {'compatibility', 'lateral_calibration_id', 'include_shared_strip',
                        'selected_original_trigger_ids', 'source_analysis_id', 'source_analysis_sha256'}
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose a completed candidate acquisition, calibration and source-plane settings')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().analyze(**data))
            if self.path == '/api/workflow/gegi-candidates/register':
                if type(data) is not dict or set(data) != {'name', 'run_ref'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a saved name and completed project-relative acquisition folder')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().register(**data))
            if self.path == '/api/workflow/gegi-candidates/reconstruct-selected':
                if (type(data) is not dict or set(data) != {'name', 'report_sha256', 'trigger_ids', 'calibration_id'}
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose a saved acquisition, original trigger IDs and matching interaction calibration')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().reconstruct_selected(**data))
            if self.path == '/api/workflow/gegi-candidates/reconstruct':
                if (type(data) is not dict or set(data) != {'name', 'report_sha256', 'trigger_id', 'calibration_id'}
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose a saved acquisition, original trigger ID and matching calibration')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().reconstruct(**data))
            if self.path == '/api/workflow/gegi-candidates/reconstruction-stop':
                if type(data) is not dict or set(data) != {'name'} or self.server.workflow_controller is None:
                    raise ValueError('Choose a running interaction reconstruction')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().reconstruction_stop(**data))
            if self.path == '/api/workflow/gegi-candidates/range':
                fields = {'name', 'report_sha256', 'analysis_id', 'analysis_sha256',
                          'radius_min_mm', 'radius_max_mm', 'profile_background'}
                geometry = (fields - {'profile_background'}) | {'hypothesis', 'tolerance_deg', 'incident_energies_keV'}
                if type(data) is not dict or set(data) not in (fields, geometry) or self.server.workflow_controller is None:
                    raise ValueError('Choose a saved map and the corresponding distance settings')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().run_range(**data))
            if self.path == '/api/workflow/gegi-candidates/start':
                common = {'name', 'seed', 'activities_bq', 'positions_mm'}
                native = {'drift_cap_ns', 'corrected_native'}
                if (type(data) is not dict or set(data) - native not in (common | {'primary_count'}, common | {'duration_s'})
                        or ('duration_s' in data and data['duration_s'] is None)
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose both sources, seed, name and either a startup count or physical duration')
                return self.send_data(200, self.server.workflow_controller.gegi_candidates().start(**data))
            if self.path in ('/api/workflow/gegi-candidates/stop', '/api/workflow/gegi-candidates/resume'):
                if (type(data) is not dict or set(data) != {'name'} or type(data['name']) is not str
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose one fresh-source acquisition by its saved name')
                control = self.server.workflow_controller.gegi_candidates()
                method = control.stop if self.path.endswith('/stop') else control.resume
                return self.send_data(200, method(data['name']))
            if self.path == '/api/workflow/gegi-dual/start':
                fields = {'source_ids', 'activities_bq', 'live_time_s', 'seed', 'name'}
                if (type(data) is not dict or not fields <= data.keys() <= fields | {'trigger_profile'}
                        or self.server.workflow_controller is None):
                    raise ValueError('Choose two source libraries, activities, duration, seed and a new name')
                return self.send_data(200, self.server.workflow_controller.gegi_dual_source().start(**data))
            if self.path == '/api/workflow/gegi-saved/reprocess':
                if type(data) is not dict or set(data)!={'campaign_id','calibration_id','name','resume'} or \
                        any(type(data[k]) is not str for k in ('campaign_id','calibration_id','name')) or \
                        type(data['resume']) is not bool or self.server.workflow_controller is None:
                    raise ValueError('Choose saved GeGI input identities, derivative name and explicit resume flag')
                workflow.run_path(data['name'])
                return self.send_data(200,self.server.workflow_controller.reprocess_gegi_saved(**data))
            if self.path == '/api/workflow/gegi-saved/stop':
                if type(data) is not dict or set(data)!={'name'} or type(data['name']) is not str or self.server.workflow_controller is None:
                    raise ValueError('Choose one running saved GeGI derivative')
                workflow.run_path(data['name'])
                return self.send_data(200,self.server.workflow_controller.stop_gegi_saved(data['name']))
            workflow_routes={'/api/workflow/check':({'config'},'check'),
                             '/api/workflow/check-catalog':({'config'},'check_catalog'),
                             '/api/workflow/check-gegi':({'config'},'check_gegi'),
                             '/api/workflow/preview-batches':({'request'},'preview_batches'),
                             '/api/workflow/check-batches':({'request'},'check_batches'),
                             '/api/workflow/start':({'check_id'},'start'),
                             '/api/workflow/stop':({'name'},'stop'),
                             '/api/workflow/resume':({'name'},'resume'),
                             '/api/workflow/inspect-failure':({'name'},'inspect_failure'),
                             '/api/workflow/recover-launch':({'name'},'recover_launch'),
                             '/api/workflow/continue-prefix':({'name','new_name'},'continue_prefix'),
                             '/api/workflow/finalize-results':({'name'},'finalize_results'),
                             '/api/workflow/verify':({'name'},'verify')}
            if self.path in workflow_routes:
                keys,method=workflow_routes[self.path]
                if type(data) is not dict or set(data)!=keys or self.server.workflow_controller is None:
                    raise ValueError('Unsupported workflow input fields')
                if method in ('check','check_catalog','check_gegi','preview_batches','check_batches'):
                    if type(data['request' if method in ('preview_batches','check_batches') else 'config']) is not dict:raise ValueError('Configuration must be a JSON object')
                elif any(type(v) is not str for v in data.values()):
                    raise ValueError('Workflow identities must be strings')
                return self.send_data(200,getattr(self.server.workflow_controller,method)(**data))
            if self.path == '/api/open-saved-gamma':
                if type(data) is not dict or data:
                    raise ValueError('Unsupported input fields or types')
                try:
                    return self.send_data(200, open_saved_gamma_example())
                except SavedGammaUnavailable:
                    return self.reject(503, 'Saved gamma example is unavailable')
                except SavedGammaOpenError:
                    return self.reject(503, 'Saved gamma example open request failed')
            gamma_routes = {'/api/gamma-check': ({'threads'}, 'check'),
                            '/api/gamma-start': ({'check_id'}, 'start'),
                            '/api/gamma-verify': ({'job_id'}, 'verify')}
            if self.path in gamma_routes:
                keys, method = gamma_routes[self.path]
                if (type(data) is not dict or set(data) != keys or
                        (method == 'check' and (type(data['threads']) is not int or data['threads'] not in (1, 2))) or
                        (method != 'check' and any(type(v) is not str for v in data.values()))):
                    raise ValueError('Unsupported input fields or types')
                if self.server.gamma_controller is None:
                    return self.reject(503, 'Gamma control is unavailable')
                if method=='start' and self.server.workflow_controller is not None:
                    with self.server.workflow_controller.scientific_entry():result=getattr(self.server.gamma_controller,method)(**data)
                else:result = getattr(self.server.gamma_controller, method)(**data)
                return self.send_data(200, result, grant_gamma_download=True)
            routes = {'/api/check': ({'name', 'detector'}, 'check'),
                      '/api/start': ({'name', 'detector'}, 'start'),
                      '/api/stop': ({'job_id'}, 'stop'), '/api/resume': ({'name'}, 'resume')}
            if self.path not in routes:
                return self.reject(404, 'Unknown local action')
            keys, method = routes[self.path]
            if type(data) is not dict or set(data) != keys or any(type(v) is not str for v in data.values()):
                raise ValueError('Unsupported input fields or types')
            if method in ('start','resume') and self.server.workflow_controller is not None:
                with self.server.workflow_controller.scientific_entry():result=getattr(self.server.controller,method)(**data)
            else:result = getattr(self.server.controller, method)(**data)
            return self.send_data(200, result)
        except (ValueError, ControlError) as error:
            return self.reject(400, str(error))
        except Exception:
            return self.reject(500, 'Local action failed; inspect the saved local control evidence')

    def do_OPTIONS(self):
        self.reject(403, 'Cross-origin control is disabled')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error('Port must be 0..65535')
    try:
        with server_lease(ROOT) as folder:
            coordination = threading.RLock()
            controller = Controller(ROOT, coordination_lock=coordination)
            gamma = GammaController(ROOT, coordination_lock=coordination, peer_busy=controller.own_busy)
            configured=WorkflowController(ROOT,coordination_lock=coordination,
                                          peer_busy=lambda: controller.own_busy() or gamma.own_busy())
            controller.set_peer_busy(lambda: gamma.own_busy() or configured.own_busy())
            gamma.set_peer_busy(lambda: controller.own_busy() or configured.own_busy())
            server = Server(args.port, controller, gamma_controller=gamma, workflow_controller=configured)
            session = server.origin + '/#' + server.token
            receipt = folder / 'server.json'
            receipt.write_text(json.dumps({'pid': os.getpid(), 'url': session, 'origin': server.origin}, indent=2), encoding='utf-8')
            print('Local control: ' + server.origin + ' (session link opens in your browser).', flush=True)
            print('Keep this terminal open. Stop waits for the current workflow stage; incomplete or uncertain workers are preserved for inspection.', flush=True)
            if not args.no_browser:
                webbrowser.open(session)
            try:
                server.serve_forever(poll_interval=0.5)
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
                # Keep scientific/job records; remove only this ephemeral session secret.
                receipt.unlink(missing_ok=True)
    except ControlAlreadyOpen:
        origin, session = existing_control_session(ROOT)
        if not args.no_browser:
            webbrowser.open(session)
        print('Local control already running: ' + origin + ' (existing session reused).', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
