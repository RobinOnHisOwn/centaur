#!/usr/bin/env python3
"""Executable browser/OAuth contracts; strict routes, separate audiences, synthetic credentials."""
import http.server
import json
import os
import pathlib
import select
import subprocess
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request


SESSION = '/session/api/cli/v1'
CONSOLE = '/api/cli/v1'
PREFIX = 'personal:usr_fixture:'
KEY = PREFIX + 'old'


class Fixture(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send_json(self, value, status=200):
        data = json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def read_request(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length', 0))).decode()
        body = json.loads(raw) if raw and self.headers.get('Content-Type') == 'application/json' else urllib.parse.parse_qs(raw)
        self.server.calls.append((self.command, self.path, body))
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith(SESSION):
            token = 'synthetic-session-access'
        elif path.startswith(CONSOLE):
            token = 'synthetic-console-access'
        else:
            return path, body
        if self.headers.get('Authorization') != 'Bearer ' + token:
            self.send_json({'error': 'wrong token audience'}, 401)
            return None, body
        return path, body

    def do_GET(self):
        path, _ = self.read_request()
        if path is None:
            return
        base = self.server.base
        if path == '/.well-known/oauth-authorization-server/cli':
            self.send_json(dict(issuer=base + '/cli', client_id='centaur-cli',
                                authorization_endpoint=base + '/cli/oauth/authorize',
                                token_endpoint=base + '/cli/oauth/token', revocation_endpoint=base + '/cli/oauth/revoke',
                                session_resource=base + SESSION, console_resource=base + CONSOLE,
                                code_challenge_methods_supported=['S256']))
        elif path == SESSION + '/me':
            self.send_json(dict(user='usr_fixture', thread_key_prefix=PREFIX,
                                session_ready=self.server.prepared,
                                principal='prn_fixture' if self.server.prepared else None, protocol_version=1))
        elif path == CONSOLE + '/me':
            self.send_json(dict(user='usr_fixture', admin=False))
        elif path == CONSOLE + '/me/connections':
            self.send_json({'connections': []})
        elif path == CONSOLE + '/roles':
            self.send_json({'error': 'admin consent required'}, 403)
        elif path == SESSION + '/sessions':
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            second = bool(query.get('after_thread_key', [''])[0])
            name = 'old2' if second else 'old'
            value = dict(items=[dict(thread_key=PREFIX + name, harness_type='pi', status='idle',
                                     archived=second, updated_at='2020-01-01T00:00:00Z')],
                         next_after_thread_key=None if second else KEY)
            if query.get('prunable_only') == ['true']:
                value['prune_older_than_days'] = 30
            self.send_json(value)
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/state':
            self.send_json(dict(session=dict(thread_key=KEY), execution=dict(execution_id='exe_fixture', status='queued'),
                                messages=[dict(role='user', parts=[dict(type='text', text='fixture prompt')])], last_event_id=1))
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/events':
            data = b'id: 1\nevent: session.execution_completed\ndata: {}\n\n'
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif path == SESSION + '/mcp/servers':
            if not self.server.prepared:
                self.send_json({'error': 'a unique personal Console principal is required; run centaur auth prepare'}, 403)
            else:
                self.send_json({'items': [dict(name='docs', url='https://mcp.example.com/mcp',
                                               status='not_connected', available=False)]})
        else:
            self.send_json({'error': 'unexpected route: ' + path}, 404)

    def do_POST(self):
        path, body = self.read_request()
        if path is None:
            return
        if path == '/cli/oauth/revoke':
            self.send_json({})
        elif path == '/cli/oauth/token':
            resource = body.get('resource', [''])[0]
            if resource not in [self.server.base + SESSION, self.server.base + CONSOLE]:
                self.send_json({'error': 'invalid resource'}, 400)
                return
            audience = 'session' if resource.endswith(SESSION) else 'console'
            self.send_json(dict(access_token=f'synthetic-{audience}-access', refresh_token='synthetic-rotated-refresh',
                                expires_in=300, token_type='Bearer',
                                scope='cli:identity cli:sessions:read cli:sessions:write cli:integrations'))
        elif path == CONSOLE + '/me/principal':
            self.server.prepared = True
            self.send_json({'principal': 'prn_fixture'})
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe=''):
            self.send_json(dict(thread_key=KEY, harness_type=body['harness_type'], status='idle',
                                created_at=[2026, 324, 0, 0, 0, 0, 0, 0, 0], updated_at=[2026, 324, 0, 0, 0, 0, 0, 0, 0]))
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/turn':
            if self.server.turn_error:
                self.send_json({'error': 'fixture enqueue unavailable'}, 503)
            else:
                self.send_json(dict(ok=True, execution_id='exe_fixture', thread_key=KEY, status='queued'))
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/archive':
            self.send_json({'archived': body['archived']})
        elif path == SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/interrupt':
            self.send_json(dict(requested=True, interrupted=True, execution_id=body['execution_id']))
        elif path in [SESSION + '/mcp/servers/docs/login', SESSION + '/mcp/servers']:
            self.send_json({'authorization_url': self.server.base + '/oauth/docs/start'})
        else:
            self.send_json({'error': 'unexpected route: ' + path}, 404)

    def do_DELETE(self):
        path, _ = self.read_request()
        if path is None:
            return
        root = SESSION + '/session/'
        if path == root + urllib.parse.quote(KEY, safe='') + '/sandbox':
            self.send_json({'released': True, 'sandbox_id': 'sandbox-fixture'})
        elif path in [root + urllib.parse.quote(PREFIX + name, safe='') + '/prune' for name in ['old', 'old2']]:
            self.send_json({'deleted': True})
        elif path == root + urllib.parse.quote(KEY, safe=''):
            self.send_json({'deleted': True})
        elif path == CONSOLE + '/me/connections/00000000-0000-0000-0000-000000000001':
            self.send_json({})
        else:
            self.send_json({'error': 'unexpected route: ' + path}, 404)


class BrowserLogin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.config = pathlib.Path(self.tmp.name) / 'config.json'
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('CENTAUR_')}
        self.env['CENTAUR_CONFIG'] = str(self.config)
        self.binary = os.environ['CENTAUR_CLI_TEST_BINARY']
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        self.server.base = f'http://127.0.0.1:{self.server.server_port}'
        self.server.calls = []
        self.server.prepared = True
        self.server.turn_error = False
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def cli(self, *args, ok=True):
        result = subprocess.run([self.binary, *args], env=self.env, capture_output=True, text=True, timeout=15)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        for secret in ['synthetic-session-access', 'synthetic-console-access', 'synthetic-rotated-refresh']:
            self.assertNotIn(secret, result.stdout + result.stderr)
        return result

    def paths(self, method):
        return [path for verb, path, _ in self.server.calls if verb == method]

    def login(self):
        process = subprocess.Popen([self.binary, 'login', '--server', self.server.base, '--no-open'],
                                   env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([process.stdout], [], [], 10)[0], 'login did not publish its authorization URL')
            line = process.stdout.readline().strip()
            self.assertTrue(line.startswith('http://'), line + process.stderr.read() if process.poll() is not None else line)
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(line).query)
            self.assertEqual(params['code_challenge_method'], ['S256'])
            callback = params['redirect_uri'][0]
            query = urllib.parse.urlencode(dict(code='synthetic-code', state=params['state'][0], iss=self.server.base + '/cli'))
            with urllib.request.urlopen(callback + '?' + query, timeout=5) as response:
                self.assertEqual(response.status, 200)
            out, err = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, err)
            self.assertNotIn('synthetic-session-access', out + err)
            self.assertNotIn('synthetic-rotated-refresh', out + err)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdout.close()
            process.stderr.close()

    def test_one_browser_login_lists_chats_and_revokes_on_logout(self):
        self.login()
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        listed = self.cli('chat', 'list', '--json')
        self.assertEqual(len(json.loads(listed.stdout)['items']), 2)
        status = self.cli('auth', 'status', '--json')
        self.assertEqual(json.loads(status.stdout)['identity']['user'], 'usr_fixture')
        self.cli('auth', 'connections', 'list')
        self.cli('auth', 'connections', 'revoke', '00000000-0000-0000-0000-000000000001')
        admin = self.cli('admin', 'status', '--json', ok=False)
        self.assertIn('HTTP 403', admin.stderr)
        self.cli('logout')
        self.assertIn('/cli/oauth/revoke', self.paths('POST'))
        self.assertNotIn('synthetic-rotated-refresh', self.config.read_text())
        resources = {body['resource'][0] for method, path, body in self.server.calls if path == '/cli/oauth/token'}
        self.assertEqual(resources, {self.server.base + SESSION, self.server.base + CONSOLE})

    def test_listing_displays_names_and_preserves_pagination(self):
        self.login()
        result = self.cli('chat', 'list', '--all')
        self.assertIn('\nold\tpi\tidle\t', result.stdout)
        self.assertIn('\nold2\tpi\tarchived\t', result.stdout)
        self.assertNotIn(PREFIX, result.stdout)
        listed = [urllib.parse.parse_qs(urllib.parse.urlsplit(path).query) for path in self.paths('GET')
                  if path.startswith(SESSION + '/sessions?')]
        self.assertEqual(len(listed), 2)
        self.assertEqual(listed[1]['after_thread_key'], [KEY])
        self.assertTrue(all(q['include_archived'] == ['true'] for q in listed))

    def test_prune_preview_and_confirmed_deletion_use_personal_namespace(self):
        self.login()
        preview = self.cli('chat', 'prune')
        self.assertIn('matched=2 deleted=0', preview.stdout)
        self.assertEqual(self.paths('DELETE'), [])
        deleted = self.cli('chat', 'prune', '--yes')
        self.assertIn('matched=2 deleted=2 skipped=0 failed=0', deleted.stdout)
        self.assertEqual(len(self.paths('DELETE')), 2)

    def test_release_uses_delete_and_requires_confirmation(self):
        self.login()
        self.cli('chat', 'release', 'old', ok=False)
        self.assertEqual(self.paths('DELETE'), [])
        result = self.cli('chat', 'release', 'old', '--yes')
        self.assertTrue(json.loads(result.stdout)['released'])
        self.assertIn(SESSION + '/session/' + urllib.parse.quote(KEY, safe='') + '/sandbox', self.paths('DELETE'))

    def test_status_history_events_archive_interrupt_and_delete(self):
        self.login()
        state = self.cli('chat', 'status', 'old', '--json')
        self.assertEqual(json.loads(state.stdout)['session']['thread_key'], KEY)
        self.assertIn('fixture prompt', self.cli('chat', 'history', 'old').stdout)
        self.assertIn('session.execution_completed', self.cli('chat', 'logs', 'old').stdout)
        self.cli('chat', 'archive', 'old')
        self.cli('chat', 'unarchive', 'old')
        self.cli('chat', 'interrupt', 'old')
        self.cli('chat', 'delete', 'old', ok=False)
        self.assertEqual(self.paths('DELETE'), [])
        self.cli('chat', 'delete', 'old', '--yes')

    def test_new_and_send_use_scoped_routes_and_stable_request_identity(self):
        self.login()
        self.cli('chat', 'new', '--name', 'old', '--harness', 'pi', '--detach', '--message', 'first', '--json')
        sent = self.cli('chat', 'send', 'old', 'second', '--request-id', 'fixed-request', '--json')
        self.assertEqual(json.loads(sent.stdout)['request_id'], 'fixed-request')
        turns = [body for method, path, body in self.server.calls if path.endswith('/turn')]
        self.assertEqual([body['message'] for body in turns], ['first', 'second'])
        self.assertEqual(turns[1]['request_id'], 'fixed-request')
        self.assertIn(CONSOLE + '/me/principal', self.paths('POST'))

    def test_invalid_new_inputs_do_not_prepare_identity(self):
        self.login()
        self.server.calls.clear()
        self.cli('chat', 'new', '--name', 'bad/name', '--detach', ok=False)
        self.assertEqual(self.server.calls, [])
        self.cli('chat', 'new', '--name', 'old', '--message', '   ', '--detach', ok=False)
        self.assertEqual(self.server.calls, [])

    def test_prepare_identity_without_creating_a_chat(self):
        self.server.prepared = False
        self.login()
        before = self.cli('auth', 'status', '--json')
        self.assertFalse(json.loads(before.stdout)['identity']['session_ready'])
        self.assertIn('centaur auth prepare', before.stderr)
        self.server.calls.clear()
        self.cli('auth', 'prepare')
        self.assertTrue(self.server.prepared)
        self.assertEqual(self.paths('POST').count(CONSOLE + '/me/principal'), 1)
        self.assertFalse(any('/session/' in path.removeprefix(SESSION) for path in self.paths('POST')))
        self.assertIn('docs', self.cli('integrations', 'list').stdout)

    def test_integrations_use_existing_registry_and_invalid_names_explain_slugs(self):
        self.login()
        self.assertIn('docs', self.cli('integrations', 'list').stdout)
        self.assertIn('/oauth/docs/start', self.cli('integrations', 'connect', 'docs').stdout)
        self.assertIn('/oauth/docs/start', self.cli('integrations', 'add', 'docs', '--url', 'https://mcp.example.com/mcp').stdout)
        self.server.calls.clear()
        error = self.cli('integrations', 'connect', 'mcp.example.com/mcp', ok=False)
        self.assertIn('integration name, not a URL', error.stderr)
        self.assertEqual(self.server.calls, [])

    def test_failed_turn_reports_failure_without_duplicate_submission(self):
        self.login()
        self.server.turn_error = True
        self.cli('chat', 'send', 'old', 'test', '--request-id', 'fixed-request', ok=False)
        self.assertEqual(sum(path.endswith('/turn') for path in self.paths('POST')), 1)

    def test_environment_machine_identity_never_silently_overrides_browser_identity(self):
        self.login()
        self.env['CENTAUR_API_TOKEN'] = 'synthetic-machine-token'
        self.cli('chat', 'list', '--json', ok=False)
        self.assertNotIn('synthetic-machine-token', self.cli('auth', 'status', ok=False).stderr)


if __name__ == '__main__':
    unittest.main()
