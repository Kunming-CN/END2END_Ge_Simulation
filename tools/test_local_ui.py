"""Real loopback protocol/security tests; saved-example browser opening is mocked."""
import copy
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import local_ui as U
import local_ui_gamma_jobs as G


SAVED_COUNTS = {'radiation_primaries': 40, 'selected_primaries': 6,
                'unprocessed_primaries': 34, 'native_calls': 4, 'injection_calibrations': 2}
SAVED_ACK = {'kind': 'saved_gamma_example_open_v1', 'status': 'browser_open_requested',
             'science_calls': 0, 'census': {key: SAVED_COUNTS[key] for key in
                 ('radiation_primaries', 'selected_primaries', 'unprocessed_primaries')}}


def checked_saved_fixture():
    """Only the already-validated helper return shape; no synthetic science validation."""
    return {'science': {'source': {'counts': SAVED_COUNTS.copy()}}}


class FakeController:
    def __init__(self, root):
        self.root = root
        self.calls = []
        self.jobs = []

    def snapshot(self):
        return {'active': None, 'jobs': self.jobs, 'runs': []}

    def check(self, **values):
        self.calls.append(values)
        return {'status': 'planned', 'verification_final': True}


class Protocol(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(G, 'gamma_environment', return_value={
            'PYTHONDONTWRITEBYTECODE': '1', 'OPENBLAS_NUM_THREADS': '1',
            'OMP_NUM_THREADS': '1', 'JULIA_PKG_OFFLINE': 'true'}))
        fixtures = U.ROOT / '.local/m11k-gamma-control-v1/backend/test-fixtures'
        fixtures.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=fixtures)
        self.opener = self.enterContext(patch.object(U.webbrowser, 'open',
            side_effect=AssertionError('Unexpected browser opening')))
        self.controller = FakeController(Path(self.temp.name))
        self.server = U.Server(0, self.controller, token='test-session-token')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.temp.cleanup()

    def request(self, method='GET', route='/api/state', body=None, headers=None):
        base = {'Host': '127.0.0.1:' + str(self.server.server_port),
                'X-Control-Token': self.server.token}
        if method == 'POST':
            base.update(Origin=self.server.origin, **{'Content-Type':'application/json'})
        if headers:
            for key, value in headers.items():
                if value is None: base.pop(key, None)
                else: base[key] = value
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=3)
        if isinstance(body, dict): body = json.dumps(body)
        connection.request(method, route, body=body, headers=base)
        response = connection.getresponse()
        result = (response.status, response.read(), dict(response.getheaders()))
        connection.close()
        return result

    def test_scenario_catalog_authorized_no_query_and_no_controller_calls(self):
        code, data, headers = self.request(route='/api/scenarios')
        catalog = json.loads(data)
        self.assertEqual(code, 200)
        self.assertEqual(catalog['kind'], 'finite_scenario_preview_v1')
        self.assertEqual(len(catalog['scenarios']), 4)
        self.assertEqual(catalog['scientific_workers_launched'], 0)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['Referrer-Policy'], 'no-referrer')
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        self.assertNotIn('Set-Cookie', headers)
        self.assertEqual(self.controller.calls, [])

    def test_saved_gamma_exact_empty_object_and_bounded_json_required(self):
        with patch.object(U, 'open_saved_gamma_example', side_effect=AssertionError('Helper called')) as helper:
            for body in ('null', '[]', '0', 'false', '""', '{bad', 'x'*4097,
                         '{"name":"a"}', '{"detector":"SAP22"}', '{"path":"private"}',
                         '{"uri":"file:///private"}', '{"scenario_id":"gamma"}', '{"unused":null}'):
                self.assertEqual(self.request('POST', '/api/open-saved-gamma', body)[0], 400)
            for headers in ({'Content-Type':'text/plain'}, {'Content-Type':'application/json; charset=utf-8'},
                            {'Transfer-Encoding':'chunked'}, {'Content-Length':'0'}, {'Content-Length':'-1'},
                            {'Content-Length':'invalid'}):
                self.assertEqual(self.request('POST', '/api/open-saved-gamma', '{}', headers)[0], 400)
        helper.assert_not_called(); self.opener.assert_not_called()
        self.assertEqual(self.controller.calls, [])

    def test_structured_input_and_size_refusal(self):
        for data in ({'name':'a','detector':'AK02','command':'echo'}, {'name':9,'detector':'AK02'}, ['a'], None):
            body = 'null' if data is None else json.dumps(data)
            self.assertEqual(self.request('POST','/api/check',body)[0], 400)
        self.assertEqual(self.request('POST','/api/check','x'*4097)[0], 400)
        self.assertEqual(self.request('POST','/api/check','{bad')[0], 400)
        self.assertEqual(self.request('POST','/api/check','{}',{'Content-Type':'text/plain'})[0], 400)
        self.assertEqual(self.controller.calls, [])
        self.assertEqual(self.request('POST','/api/check',{'name':'a','detector':'SAP22'})[0], 200)
        self.assertEqual(self.controller.calls, [{'name':'a','detector':'SAP22'}])

    def completed_fixture(self):
        folder = U.guarded(self.controller.root, U.BASE+'/own')
        folder.mkdir(parents=True)
        body = b'{"complete":true}\n'
        (folder/'run.json').write_bytes(body)
        complete = {'manifest_sha256':'unused', 'artifacts': {'run.json':{'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)}}}
        complete_bytes = json.dumps(complete).encode()
        (folder/'COMPLETE.json').write_bytes(complete_bytes)
        self.controller.jobs = [{'name':'own','status':'completed','complete_sha256':hashlib.sha256(complete_bytes).hexdigest()}]
        return folder, body

    def test_owned_allowlist_and_exact_byte_download(self):
        folder, body = self.completed_fixture()
        code, data, headers = self.request(route='/api/file?name=own&file=run.json')
        self.assertEqual((code,data),(200,body)); self.assertIn('attachment',headers['Content-Disposition'])
        for route in ('/api/file?name=other&file=run.json', '/api/file?name=own&file=../../secret',
                      '/api/file?name=own&file=run.json&file=manifest.json','/api/file?name=own&file=inputs/0'):
            self.assertEqual(self.request(route=route)[0], 400)

    def test_changed_artifacts_and_receipts_refuse_download(self):
        folder, body = self.completed_fixture()
        (folder/'run.json').write_bytes(body+b'changed')
        self.assertEqual(self.request(route='/api/file?name=own&file=run.json')[0], 400)
        (folder/'run.json').write_bytes(body)
        (folder/'COMPLETE.json').write_bytes(b'{}')
        self.assertEqual(self.request(route='/api/file?name=own&file=run.json')[0], 400)

    def test_path_and_single_server_lease(self):
        for path in ('../a','/absolute','C:/private','a/../b','a//b'):
            with self.assertRaises(ValueError): U.guarded(self.controller.root,path)
        with U.server_lease(self.controller.root):
            with self.assertRaises((RuntimeError, OSError)):
                with U.server_lease(self.controller.root): pass
        # Released file remains evidence; a subsequent process can acquire it.
        with U.server_lease(self.controller.root): pass

    def control_session_receipt(self, **changes):
        saved = {'pid': 1, 'url': self.server.origin + '/#' + self.server.token,
                 'origin': self.server.origin}
        saved.update(changes)
        receipt = U.guarded(self.controller.root, U.STATE + '/server.json')
        receipt.write_text(json.dumps(saved), encoding='utf-8')
        return receipt

    def test_repeated_launch_opens_verified_existing_session_and_retains_lease(self):
        with U.server_lease(self.controller.root):
            receipt = self.control_session_receipt()
            original = receipt.read_bytes()
            with patch.object(U, 'ROOT', self.controller.root), \
                 patch.object(U, 'Controller', side_effect=AssertionError('Second controller')), \
                 patch.object(U.webbrowser, 'open', return_value=True) as opened:
                self.assertEqual(U.main([]), 0)
            opened.assert_called_once_with(self.server.origin + '/#' + self.server.token)
            self.assertEqual(receipt.read_bytes(), original)
            with self.assertRaises(U.ControlAlreadyOpen):
                with U.server_lease(self.controller.root): pass
        self.assertEqual(self.controller.calls, [])

    def test_repeated_no_browser_launch_verifies_without_opening_browser(self):
        with U.server_lease(self.controller.root):
            receipt = self.control_session_receipt()
            original = receipt.read_bytes()
            with patch.object(U, 'ROOT', self.controller.root), \
                 patch.object(U, 'Controller', side_effect=AssertionError('Second controller')):
                self.assertEqual(U.main(['--no-browser']), 0)
            self.assertEqual(receipt.read_bytes(), original)
        self.opener.assert_not_called()
        self.assertEqual(self.controller.calls, [])

    def test_repeated_launch_refuses_invalid_receipt_before_any_connection(self):
        with U.server_lease(self.controller.root):
            for changes in ({'origin': 'https://example.com'},
                            {'origin': 'http://127.0.0.1:0'},
                            {'url': self.server.origin + '/?other=1#' + self.server.token},
                            {'url': self.server.origin + '/#bad\r\nheader'},
                            {'pid': True}):
                with self.subTest(changes=changes):
                    receipt = self.control_session_receipt(**changes)
                    original = receipt.read_bytes()
                    with patch.object(U, 'ROOT', self.controller.root), \
                         patch.object(U, 'Controller', side_effect=AssertionError('Second controller')), \
                         patch.object(U, 'HTTPConnection') as connection:
                        with self.assertRaisesRegex(RuntimeError, 'could not be verified'):
                            U.main([])
                    connection.assert_not_called()
                    self.assertEqual(receipt.read_bytes(), original)
        self.opener.assert_not_called()

    def test_repeated_launch_refuses_missing_or_unresponsive_session(self):
        with U.server_lease(self.controller.root):
            with patch.object(U, 'ROOT', self.controller.root), \
                 patch.object(U, 'Controller', side_effect=AssertionError('Second controller')), \
                 patch.object(U, 'HTTPConnection', side_effect=ConnectionRefusedError) as connection:
                with self.assertRaisesRegex(RuntimeError, 'could not be verified'):
                    U.main([])
                connection.assert_not_called()
                receipt = self.control_session_receipt()
                original = receipt.read_bytes()
                with self.assertRaisesRegex(RuntimeError, 'could not be verified'):
                    U.main([])
                connection.assert_called_once()
                self.assertEqual(receipt.read_bytes(), original)
        self.opener.assert_not_called()

    def test_released_lease_starts_fresh_server_and_ignores_stale_receipt(self):
        with U.server_lease(self.controller.root):
            receipt = self.control_session_receipt(url=self.server.origin + '/#stale-token')
        with patch.object(U, 'ROOT', self.controller.root), \
             patch.object(U, 'Controller'), patch.object(U, 'GammaController'), \
             patch.object(U, 'WorkflowController'), patch.object(U, 'Server') as server, \
             patch.object(U, 'HTTPConnection') as connection:
            server.return_value.origin = 'http://127.0.0.1:12345'
            server.return_value.token = 'new-test-session'
            self.assertEqual(U.main(['--no-browser']), 0)
        server.assert_called_once()
        server.return_value.serve_forever.assert_called_once_with(poll_interval=0.5)
        server.return_value.server_close.assert_called_once()
        connection.assert_not_called()
        self.opener.assert_not_called()
        self.assertFalse(receipt.exists())
        with U.server_lease(self.controller.root): pass

    def gamma_fixture(self):
        from test_local_ui_gamma_jobs import Runner
        self.gamma_runner = Runner()
        self.gamma = U.GammaController(self.controller.root, self.gamma_runner, identity_probe=lambda pid: None)
        self.server.gamma_controller = self.gamma
        return self.gamma

    def test_gamma_source_bound_owned_loopback_full_workflow_once(self):
        import local_ui_gamma_jobs as G
        gamma = self.gamma_fixture()
        self.assertEqual(Path(G.__file__).resolve(), U.ROOT / 'tools/local_ui_gamma_jobs.py')
        self.assertEqual(Path(U.__file__).resolve(), U.ROOT / 'tools/local_ui.py')
        code, data, headers = self.request('POST', '/api/gamma-check', {'threads': 2})
        checked = json.loads(data); self.assertEqual((code, checked['status']), (200, 'checked_no_execution'))
        self.assertIn('Path=/api/gamma-file; HttpOnly; SameSite=Strict', headers['Set-Cookie'])
        code, data, _ = self.request('POST', '/api/gamma-start', {'check_id': checked['check_id']})
        job_id = json.loads(data)['job']['id']; self.assertEqual(code, 200)
        gamma.wait_for_idle()
        code, data, state_headers = self.request()
        state = json.loads(data)
        self.assertEqual(code, 200); self.assertEqual(state['gamma']['jobs'][0]['id'], job_id)
        self.assertEqual(state['gamma']['jobs'][0]['status'], 'completed')
        self.assertIn('Path=/api/file;', state_headers['Set-Cookie'])
        self.assertNotIn('gamma', state_headers['Set-Cookie'])
        code, data, verify_headers = self.request('POST', '/api/gamma-verify', {'job_id': job_id})
        verified = json.loads(data)
        self.assertEqual((code, verified['status'], verified['scientific_workers_launched']), (200, 'verified', 0))
        browser = {'X-Control-Token': '', 'Cookie': verify_headers['Set-Cookie'].split(';')[0], 'Sec-Fetch-Site': 'same-origin'}
        for artifact in ('run.json', 'COMPLETE.json', 'AK02/signals.csv', 'SAP22/signals.csv'):
            route = '/api/gamma-file?job_id=' + job_id + '&file=' + artifact
            code, body, response_headers = self.request(route=route, headers=browser)
            self.assertEqual((code, body), (200, gamma._path(gamma._find(job_id), artifact).read_bytes()))
            self.assertIn('attachment;', response_headers['Content-Disposition'])
        # Replayed start returns the same job and does not dispatch again.
        code, data, _ = self.request('POST', '/api/gamma-start', {'check_id': checked['check_id']})
        self.assertEqual((code, json.loads(data)['job']['id']), (200, job_id))
        self.assertEqual([v[0] for v in self.gamma_runner.calls], ['check', 'run', 'verify', 'verify'])
        self.assertEqual(self.controller.calls, [])

    def test_gamma_exact_fields_types_methods_before_controller(self):
        gamma = self.gamma_fixture()
        with patch.object(gamma, 'check', side_effect=AssertionError('Unexpected Gamma check')) as provider:
            for value in ({}, {'threads': True}, {'threads': 0}, {'threads': 3}, {'threads': 2.0},
                          {'threads': '2'}, {'threads': None}, {'threads': 2, 'model': 'AK02'},
                          {'threads': 2, 'output': 'example'}, {'threads': 2, 'policy': 'record'}):
                self.assertEqual(self.request('POST', '/api/gamma-check', value)[0], 400)
            for raw in ('[]', 'null', '{"threads":1,"threads":2}', '{"threads":NaN}'):
                self.assertEqual(self.request('POST', '/api/gamma-check', raw)[0], 400)
            for route in ('/api/gamma-check?', '/api/gamma-check?threads=2', '/api/gamma-check/',
                          '/api/gamma-check/path', '/api/gamma-check#fragment'):
                self.assertEqual(self.request('POST', route, {'threads': 2})[0], 404)
            self.assertEqual(self.request(route='/api/gamma-check')[0], 404)
            self.assertEqual(self.request(route='/api/gamma-state')[0], 404)
            self.assertEqual(self.request('HEAD', '/api/gamma-check')[0], 501)
        provider.assert_not_called()
        for route, good in (('/api/gamma-start', {'check_id': 'a' * 64}), ('/api/gamma-verify', {'job_id': 'a' * 32})):
            for bad in ({}, {'ticket': 'a' * 64}, {'name': 'example'}, {next(iter(good)): True}, {**good, 'threads': 2}):
                self.assertEqual(self.request('POST', route, bad)[0], 400)
        self.assertEqual(self.gamma_runner.calls, [])
        self.assertEqual(self.controller.calls, [])

    def test_gamma_download_fixed_query_ownership_rehashed_artifacts(self):
        gamma = self.gamma_fixture()
        ticket = gamma.check()['check_id']; job_id = gamma.start(ticket)['job']['id']; gamma.wait_for_idle()
        prefix = '/api/gamma-file?job_id=' + job_id
        for route in ('/api/gamma-file', prefix, prefix + '&file=run.json&file=COMPLETE.json',
                      prefix + '&file=../run.json', prefix + '&file=worker.log', prefix + '&file=gamma.html',
                      prefix + '&file=run.json&path=example', prefix + '&file=C:/private',
                      prefix + '&file=run.json#selector',
                      '/api/gamma-file?job_id=' + 'f' * 32 + '&file=run.json'):
            self.assertEqual(self.request(route=route)[0], 400)
        route = prefix + '&file=AK02/signals.csv'
        job = gamma._find(job_id); path = gamma._path(job, 'AK02/signals.csv'); path.write_bytes(b'changed')
        self.assertEqual(self.request(route=route)[0], 400)
        complete_path = gamma._path(job, 'COMPLETE.json'); complete = json.loads(complete_path.read_bytes())
        complete['artifacts']['AK02/signals.csv'] = dict(bytes=7, sha256=hashlib.sha256(b'changed').hexdigest())
        complete_path.write_text(json.dumps(complete))
        code, body, _ = self.request(route=route)
        self.assertEqual(code, 400); self.assertEqual(json.loads(body), {'error': 'Verified Gamma artifact is unavailable or changed.'})


class SavedGammaHelper(unittest.TestCase):
    def setUp(self):
        base=U.ROOT/'.local/product-delivery-v1/implementation-tests';base.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.addCleanup(self.temp.cleanup)
        root_patch=patch.object(U,'ROOT',Path(self.temp.name));root_patch.start();self.addCleanup(root_patch.stop)
        (U.ROOT/'tools').mkdir()
        (U.ROOT/'tools/gamma_publication.py').write_text('# optional validator presence fixture',encoding='utf-8')

    def test_runtime_without_optional_validator_is_unavailable_before_import(self):
        (U.ROOT/'.local/m11d-gamma-showcase-v1/bundle').mkdir(parents=True)
        (U.ROOT/'tools/gamma_publication.py').unlink()
        with patch('importlib.import_module') as imported,patch.object(U.webbrowser,'open') as opened:
            with self.assertRaises(U.SavedGammaUnavailable):U.open_saved_gamma_example()
        imported.assert_not_called();opened.assert_not_called()

    def test_fixed_target_opens_only_after_completed_validation(self):
        import gamma_publication as G
        sequence = []
        bundle = U.ROOT / '.local/m11d-gamma-showcase-v1/bundle'
        bundle.mkdir(parents=True)
        def checked(path):
            self.assertEqual(path, bundle); sequence.append('validated')
            return checked_saved_fixture()
        def opened(target):
            self.assertEqual(sequence, ['validated'])
            self.assertEqual(target, (bundle / 'gamma.html').as_uri())
            sequence.append('open_requested'); return True
        with patch.object(G, 'validate_bundle', side_effect=checked) as validator, \
             patch.object(U.webbrowser, 'open', side_effect=opened) as opener:
            self.assertEqual(U.open_saved_gamma_example(), SAVED_ACK)
        validator.assert_called_once(); opener.assert_called_once()
        self.assertEqual(sequence, ['validated', 'open_requested'])

    def test_invalid_checked_census_never_opens(self):
        import gamma_publication as G
        (U.ROOT/'.local/m11d-gamma-showcase-v1/bundle').mkdir(parents=True)
        bad = [None, {}, {'science':{}}]
        for value in (None, '40', 40.0, True, 39):
            item = checked_saved_fixture(); item['science']['source']['counts']['radiation_primaries'] = value
            bad.append(item)
        missing = checked_saved_fixture(); del missing['science']['source']['counts']['selected_primaries']
        bad.append(missing)
        for item in bad:
            with patch.object(G, 'validate_bundle', return_value=copy.deepcopy(item)), \
                 patch.object(U.webbrowser, 'open') as opener:
                with self.assertRaises(U.SavedGammaUnavailable): U.open_saved_gamma_example()
            opener.assert_not_called()

    def test_completed40_fixed_bundle_is_preferred(self):
        import gamma_publication as G
        bundle=U.ROOT/'.local/gamma-complete-v1/bundle';bundle.mkdir(parents=True)
        data={'kind':'saved_gamma_complete_showcase_v1','science':{'source':{'counts':{
            'radiation_primaries':40,'processed_primaries':40,'unprocessed_primaries':0}}}}
        with patch.object(G,'validate_bundle',return_value=data) as validator, \
             patch.object(U.webbrowser,'open',return_value=True) as opener:
            result=U.open_saved_gamma_example()
        validator.assert_called_once_with(bundle);opener.assert_called_once_with((bundle/'gamma.html').as_uri())
        self.assertEqual(result['census'],{'radiation_primaries':40,'selected_primaries':40,'unprocessed_primaries':0})
        self.assertEqual(result['science_calls'],0)

    def test_public_only_completed40_opens_checked_snapshot_without_science(self):
        import gamma_publication as G
        bundle=U.ROOT/'docs/examples/gamma-native';bundle.mkdir(parents=True)
        data={'kind':'saved_gamma_complete_showcase_v1','science':{'source':{'counts':{
            'radiation_primaries':40,'processed_primaries':40,'unprocessed_primaries':0}}}}
        with patch.object(G,'validate_bundle',return_value=data) as validator, \
             patch.object(U.webbrowser,'open',return_value=True) as opener:
            result=U.open_saved_gamma_example()
        validator.assert_called_once_with(bundle)
        opener.assert_called_once_with((bundle/'gamma.html').as_uri())
        self.assertEqual(result['census'],{'radiation_primaries':40,'selected_primaries':40,'unprocessed_primaries':0})
        self.assertEqual(result['science_calls'],0)

    def test_partial_or_corrupt_private_run_refuses_public_fallback(self):
        import gamma_publication as G
        private=U.ROOT/'.local/gamma-complete-v1';private.mkdir(parents=True)
        (U.ROOT/'docs/examples/gamma-native').mkdir(parents=True)
        for exists in (False,True):
            bundle=private/'bundle'
            if exists:bundle.mkdir()
            with patch.object(G,'validate_bundle',side_effect=ValueError('Invalid private evidence')) as validator, \
                 patch.object(U.webbrowser,'open') as opener:
                with self.assertRaises(U.SavedGammaUnavailable):U.open_saved_gamma_example()
            if exists:validator.assert_called_once_with(bundle)
            else:validator.assert_not_called()
            opener.assert_not_called()

    def test_public_snapshot_requires_complete40_not_original6(self):
        import gamma_publication as G
        bundle=U.ROOT/'docs/examples/gamma-native';bundle.mkdir(parents=True)
        incomplete={'kind':'saved_gamma_complete_showcase_v1','science':{'source':{'counts':{
            'radiation_primaries':40,'processed_primaries':39,'unprocessed_primaries':1}}}}
        for data in (checked_saved_fixture(),incomplete):
            with patch.object(G,'validate_bundle',return_value=data),patch.object(U.webbrowser,'open') as opener:
                with self.assertRaises(U.SavedGammaUnavailable):U.open_saved_gamma_example()
            opener.assert_not_called()


if __name__ == '__main__': unittest.main()
