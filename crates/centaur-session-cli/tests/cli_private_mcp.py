#!/usr/bin/env python3
"""Private registration CLI contracts; synthetic browser credentials and loopback only."""
import json
import socket
import unittest
import urllib.parse

from cli_browser_login import BrowserLogin, Fixture, CONSOLE

BASE = CONSOLE + '/mcp/registrations'


class Registrations(Fixture):
    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path != BASE:
            return super().do_GET()
        path, _ = self.read_request()
        if path is None:
            return
        page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('page', ['1'])[0])
        if self.server.deny_registry == page:
            return self.send_json({'error': 'synthetic-private-response-do-not-print'}, 403)
        rows = self.server.registrations
        self.send_json({'data': rows[page - 1:page], 'meta': {'page': page, 'total_pages': max(1, len(rows))}})

    def do_POST(self):
        if self.path != BASE:
            return super().do_POST()
        path, body = self.read_request()
        if path is not None:
            row = dict(body['data'], id='pmr_fixture', owned=True)
            self.server.registrations.append(row)
            if self.server.drop_create:
                self.connection.shutdown(socket.SHUT_RDWR)
                self.connection.close()
                return
            self.send_json({'data': row}, 201)

    def do_PATCH(self):
        path, body = self.read_request()
        if path == BASE + '/pmr_fixture':
            self.server.registrations[0].update(body['data'])
            self.send_json({'data': self.server.registrations[0]})
        elif path is not None:
            self.send_json({'error': 'unexpected route'}, 404)

    def do_DELETE(self):
        if self.path != BASE + '/pmr_fixture':
            return super().do_DELETE()
        path, _ = self.read_request()
        if path is not None:
            self.server.registrations.clear()
            self.send_response(204)
            self.send_header('Content-Length', '0')
            self.end_headers()


class PrivateMcp(BrowserLogin):
    def setUp(self):
        super().setUp()
        self.server.RequestHandlerClass = Registrations
        self.server.registrations = []
        self.server.deny_registry = 0
        self.server.drop_create = False

    def test_crud_uses_the_console_identity_not_session_routes(self):
        self.login()
        added = self.cli('integrations', 'servers', 'add', 'Homelab', '--url', 'https://mcp.example.test/mcp')
        self.assertEqual(json.loads(added.stdout)['data']['id'], 'pmr_fixture')
        self.assertIn('not connected', added.stderr.lower())
        listed = self.cli('integrations', 'servers', 'list')
        self.assertEqual(json.loads(listed.stdout)['data'][0]['name'], 'Homelab')
        self.cli('integrations', 'servers', 'edit', 'pmr_fixture', '--name', 'Updated')
        self.assertEqual(self.server.registrations[0]['name'], 'Updated')
        self.cli('integrations', 'servers', 'remove', 'pmr_fixture', '--yes')
        self.assertEqual(self.server.registrations, [])
        self.assertEqual(self.paths('DELETE'), [BASE + '/pmr_fixture'])
        self.assertEqual([body for method, path, body in self.server.calls if method == 'POST' and path == BASE],
                         [{'data': {'name': 'Homelab', 'url': 'https://mcp.example.test/mcp'}}])

    def test_invalid_inputs_and_missing_confirmation_send_no_requests(self):
        self.login()
        self.server.calls.clear()
        for args in [
            ('add', '   ', '--url', 'https://mcp.example.test/mcp'),
            ('add', 'bad', '--url', 'https://user:synthetic-secret@mcp.example.test/mcp'),
            ('add', 'bad', '--url', 'https://mcp.example.test/mcp?token=synthetic-secret'),
            ('add', 'bad', '--url', 'http://mcp.example.test/mcp'),
            ('edit', '../bad', '--name', 'x'),
            ('edit', 'pmr_fixture'),
            ('remove', 'pmr_fixture'),
        ]:
            result = self.cli('integrations', 'servers', *args, ok=False)
            self.assertNotIn('synthetic-secret', result.stderr)
        self.assertEqual(self.server.calls, [])

    def test_machine_identity_cannot_register_private_servers(self):
        self.cli('--auth-mode', 'machine', 'integrations', 'servers', 'add', 'Homelab',
                 '--url', 'https://mcp.example.test/mcp', ok=False)
        self.assertEqual(self.server.calls, [])

    def test_list_aggregates_pages_and_errors_never_print_response_content(self):
        self.login()
        self.server.registrations = [dict(id='pmr_' + name, name=name, url='https://mcp.example.test/mcp')
                                     for name in ['first', 'second']]
        result = self.cli('integrations', 'servers', 'list')
        self.assertEqual(len(json.loads(result.stdout)['data']), 2)
        self.server.deny_registry = 2
        result = self.cli('integrations', 'servers', 'list', ok=False)
        self.assertEqual(result.stdout, '')
        self.assertNotIn('synthetic-private-response-do-not-print', result.stderr)

    def test_ambiguous_create_is_not_retried(self):
        self.login()
        self.server.drop_create = True
        result = self.cli('integrations', 'servers', 'add', 'Homelab', '--url', 'https://mcp.example.test/mcp', ok=False)
        self.assertEqual(self.paths('POST').count(BASE), 1)
        self.assertEqual(len(self.server.registrations), 1)
        self.assertEqual(result.stdout, '')
        self.assertIn('not retried', result.stderr)


if __name__ == '__main__':
    names = [name for name in PrivateMcp.__dict__ if name.startswith('test_')]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(PrivateMcp(name) for name in names))
    raise SystemExit(not result.wasSuccessful())
