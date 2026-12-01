from base64 import b64encode
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import agent_sessions as sessions
import handoff as h
import opencode_v2 as v2
import workbench


SESSION = 'ses_open2Fixture'
SELECT = f'/api/session/{SESSION}'
MESSAGES = SELECT + '/message?order=desc&limit='
LIST = '/api/session?limit=80&order=desc&parentID=null&archived=false'


class OpenCodeV2Tests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name).resolve()
        self.card = {'id': SESSION, 'title': 'Synthetic', 'time': {'updated': 1000},
                     'location': {'directory': str(self.project)}}
        self.payloads = {'/api/info': {'version': '2.4.3'}, LIST: {'data': [self.card]}, SELECT: {'data': self.card},
                         MESSAGES + '40': {'data': []}}
        self.requests = []
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                fixture.requests.append((self.path, self.headers.get('Authorization')))
                payload = fixture.payloads[self.path]
                status, headers, body = payload if isinstance(payload, tuple) else (200, {}, json.dumps(payload).encode())
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        self.url = f'http://127.0.0.1:{server.server_port}'
        env = patch.dict(os.environ, {v2.URL_ENV: self.url, v2.PASSWORD_ENV: 'fixture-password',
                                      v2.DISCOVERY_ENV: '', 'XDG_STATE_HOME': str(self.project / 'state'),
                                      'MEGAWORKING_HOME': str(self.project / 'store')})
        env.start()
        self.addCleanup(env.stop)

    def register(self, **changes):
        path = Path(os.environ['XDG_STATE_HOME']) / 'opencode' / 'service.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {'url': self.url, 'version': '2.4.3', 'pid': 1234, 'password': 'managed-secret', **changes}
        path.write_text(json.dumps(record), encoding='utf-8')
        self.payloads['/api/info']['pid'] = 1234

    def test_managed_service_reads_selected_session_without_explicit_settings(self):
        self.register()
        self.payloads[MESSAGES + '40']['data'] = [{'id': 'u1', 'type': 'user', 'text': 'Inspect the fixture'}]
        with patch.dict(os.environ, {v2.URL_ENV: ''}):
            result = sessions.list_sessions('opencode')
            self.assertEqual([card['id'] for card in result['sessions']], [SESSION])
            self.assertEqual([path for path, _ in self.requests], ['/api/info', LIST])
            preview = workbench.mutate('session-preview', {'agent': 'opencode', 'id': SESSION})
        self.assertEqual(preview['request'], 'Inspect the fixture')
        self.assertNotIn('sourceService', preview)
        self.assertNotIn('managed-secret', json.dumps(preview))
        self.assertTrue(all(auth == 'Basic ' + b64encode(b'opencode:managed-secret').decode()
                            for _, auth in self.requests))

    def test_explicit_service_wins_and_discovery_can_be_disabled(self):
        self.register()
        self.assertIsNotNone(v2.active_client())
        self.assertEqual(self.requests, [('/api/info', 'Basic ' + b64encode(b'opencode:fixture-password').decode())])
        with patch.dict(os.environ, {v2.URL_ENV: '', v2.DISCOVERY_ENV: '0'}):
            self.assertIsNone(v2.active_client())
        self.assertEqual(len(self.requests), 1)

    def test_managed_service_checks_url_shape_and_exact_identity(self):
        with patch.dict(os.environ, {v2.URL_ENV: ''}):
            for changes in ({'url': 'https://example.invalid'}, {'url': self.url + '/elsewhere'},
                            {'pid': True}, {'password': None}, {'version': '1.19.6'}):
                with self.subTest(changes=changes):
                    self.register(**changes)
                    self.assertIsNone(v2.active_client())
            self.assertEqual(self.requests, [])
            self.register(pid=1235)
            self.assertIsNone(v2.active_client())
            self.register(version='2.2.6')
            self.assertIsNone(v2.active_client())
            self.assertEqual([path for path, _ in self.requests], ['/api/info', '/api/info'])

    @unittest.skipUnless(os.name == 'nt', 'Windows console launch')
    def test_managed_launch_is_pinned_and_replacement_does_not_launch(self):
        self.register()
        self.payloads[MESSAGES + '40']['data'] = [{'id': 'u1', 'type': 'user', 'text': 'Inspect the fixture'}]
        launch = Mock()
        launch.return_value.wait.side_effect = subprocess.TimeoutExpired('verified.exe', 0.35)
        create_console = SimpleNamespace(Popen=launch, CREATE_NEW_CONSOLE=subprocess.CREATE_NEW_CONSOLE,
                                         TimeoutExpired=subprocess.TimeoutExpired)
        with patch.dict(os.environ, {v2.URL_ENV: ''}), patch('agent_tools.probe', return_value=(True, ['verified.exe'])), \
                patch.object(v2, 'launcher', return_value=['verified.exe']), patch.object(workbench, 'subprocess', create_console):
            preview = sessions.prepare('opencode', SESSION)
            workbench.launch_session(preview, 'opencode')
            self.assertEqual(launch.call_args.args[0], ['verified.exe', '--server', self.url, '--prompt', preview['packet']])
            self.assertEqual(launch.call_args.kwargs['env']['OPENCODE_PASSWORD'], 'managed-secret')
            self.assertEqual(launch.call_args.kwargs['cwd'], str(self.project))
            launch.reset_mock()
            self.register(pid=1235)
            self.payloads['/api/info']['pid'] = 1235
            self.assertNotEqual(sessions.prepare('opencode', SESSION)['stamp'], preview['stamp'])
            with self.assertRaisesRegex(h.HandoffError, 'OpenCode'):
                workbench.launch_session(preview, 'opencode')
            launch.assert_not_called()

    def test_listing_requests_only_metadata_and_filters_unsafe_cards(self):
        self.payloads[LIST]['data'] += [None, {**self.card, 'parentID': SESSION},
                                       {**self.card, 'time': {'updated': 1000, 'archived': 1001}},
                                       {**self.card, 'location': {'directory': '//example.invalid/share'}},
                                       {**self.card, 'location': {'directory': 'relative/path'}}]
        result = sessions.list_sessions('opencode')
        self.assertEqual(result['backend'], 'opencode-v2')
        self.assertEqual([card['id'] for card in result['sessions']], [SESSION])
        self.assertEqual(result['sessions'][0]['directory'], str(self.project))
        expected = 'Basic ' + b64encode(b'opencode:fixture-password').decode()
        self.assertEqual(self.requests, [('/api/info', expected), (LIST, expected)])
        self.assertTrue(workbench.discover_agents({})['opencode'])

    def test_preview_ignores_attachments_tools_duplicates_and_other_locations(self):
        def user(uid, text, **extras):
            return {'id': uid, 'type': 'user', 'text': text, **extras}

        records = [
            {'id': 'a1', 'type': 'assistant', 'content': [{'type': 'reasoning', 'text': 'THINK_ONLY'},
                                                       {'type': 'tool', 'text': 'TOOL_ONLY'},
                                                       {'type': 'text', 'text': 'Pending, token=fixture-secret'}]},
            user('u1', 'Continue'), user('u2', 'Review A17 without editing.'),
            {'id': 's1', 'type': 'synthetic', 'text': 'SYNTHETIC_ONLY'},
            user('u3', 'Run tests'), user('u3', 'Run tests'), user('u4', 'Run tests', files=[{'id': 'attachment'}]),
            user('u5', 'Run tests'), {'id': 'b1', 'type': 'location-switched'}, user('u6', 'Run tests'),
        ]
        self.payloads[MESSAGES + '40']['data'] = records
        preview = sessions.prepare('opencode', SESSION, with_skills=True)
        self.assertTrue(preview['followUp'])
        self.assertEqual(preview['earlierRequest'], 'Review A17 without editing.')
        self.assertEqual(preview['report'], 'Pending, [redacted]')
        self.assertEqual(preview['skills']['best'], 2)
        self.assertEqual(preview['skills']['items'], [])
        for forbidden in ('THINK_ONLY', 'TOOL_ONLY', 'SYNTHETIC_ONLY', 'fixture-secret', 'Run tests'):
            self.assertNotIn(forbidden, preview['packet'])
        records.insert(8, user('u7', 'Please run the tests'))
        updated = sessions.prepare('opencode', SESSION, with_skills=True)
        self.assertEqual(updated['skills']['items'][0]['count'], 3)
        self.assertEqual(updated['packet'], preview['packet'])
        self.assertLessEqual(updated['bytes'], h.PROMPT_LIMIT)
        self.assertFalse((self.project / '.agents').exists())
        records.insert(2, {'id': 'compact', 'type': 'compaction'})
        self.assertFalse(sessions.prepare('opencode', SESSION)['earlierRequest'])
        records.insert(0, {'id': 'moved', 'type': 'location-switched'})
        with self.assertRaises(h.HandoffError):
            sessions.prepare('opencode', SESSION)

    def test_read_limit_retries_a_smaller_page_once_and_never_follows_redirects(self):
        oversized = (200, {'Content-Length': str(v2.RESPONSE_LIMIT + 1)}, b'')
        self.payloads[MESSAGES + '40'] = oversized
        self.payloads[MESSAGES + '12'] = {'data': [{'id': 'u1', 'type': 'user', 'text': 'Check local fixtures'}]}
        self.assertEqual(sessions.prepare('opencode', SESSION)['request'], 'Check local fixtures')
        self.assertEqual([path for path, _ in self.requests[-3:-1]], [MESSAGES + '40', MESSAGES + '12'])
        self.payloads[MESSAGES + '12'] = oversized
        with self.assertRaisesRegex(h.HandoffError, 'read limit'):
            sessions.prepare('opencode', SESSION)
        self.payloads['/api/info'] = (302, {'Location': self.url + '/redirect'}, b'')
        with self.assertRaises(h.HandoffError):
            sessions.list_sessions('opencode')
        self.assertFalse(any(path == '/redirect' for path, _ in self.requests))

    def test_long_text_request_keeps_final_constraint_under_the_same_budget(self):
        raw = ('Inspect receipt R32 in receipts.csv. ' + 'background ' * 240
               + 'token=fixture-secret Do not re-submit the receipt.')
        self.payloads[MESSAGES + '40']['data'] = [{'id': 'u1', 'type': 'user', 'text': raw}]
        preview = workbench.mutate('session-preview', {'agent': 'opencode', 'id': SESSION})
        excerpt = json.loads(preview['packet'].splitlines()[-1])['recent_user_request']
        self.assertTrue(excerpt.startswith('Inspect receipt R32 in receipts.csv.'))
        self.assertTrue(excerpt.endswith('[redacted] Do not re-submit the receipt.'))
        self.assertEqual(excerpt.count('[middle omitted]'), 1)
        self.assertLessEqual(h.byte_count(excerpt), 950)
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)

    def test_tail_is_not_recovered_from_a_truncated_or_attached_request(self):
        for raw, extra in (('x' * 20_001 + ' TAIL', {}),
                           ('x' * 1100 + ' TAIL', {'files': [{'id': 'attachment'}]})):
            with self.subTest(extra=extra):
                self.payloads[MESSAGES + '40']['data'] = [{'id': 'u1', 'type': 'user', 'text': raw, **extra}]
                preview = sessions.prepare('opencode', SESSION)
                self.assertNotIn('TAIL', preview['request'])
                self.assertTrue(preview['request'].endswith('...'))

    def test_rejects_nonlocal_configuration_bad_ids_and_incompatible_server(self):
        for url in ('http://localhost:4096', 'http://10.0.0.1:4096', 'http://127.0.0.1:70000',
                    'http://127.0.0.1:4096/?query', 'http://user@127.0.0.1:4096', 'http://127.0.0.1:4096/api'):
            with self.subTest(url=url), patch.dict(os.environ, {v2.URL_ENV: url}), self.assertRaisesRegex(h.HandoffError, v2.URL_ENV):
                sessions.list_sessions('opencode')
        with self.assertRaisesRegex(h.HandoffError, 'session ID'):
            sessions.prepare('opencode', 'ses_path/extra')
        self.assertEqual(self.requests, [])
        for payload, expected in (({'version': '1.19.6'}, 'not OpenCode V2'),
                                  ((401, {}, b'password should not be shown'), 'authentication failed'),
                                  ((200, {}, b'bad json'), 'invalid session JSON')):
            self.payloads['/api/info'] = payload
            with self.assertRaisesRegex(h.HandoffError, expected):
                sessions.list_sessions('opencode')

    def test_secret_can_be_removed_from_child_environment_without_losing_api_access(self):
        with patch.object(v2, '_password', None):
            v2.isolate_password()
            self.assertNotIn(v2.PASSWORD_ENV, os.environ)
            self.assertEqual(len(sessions.list_sessions('opencode')['sessions']), 1)
            self.assertTrue(all(auth for _, auth in self.requests))

    def test_v2_launch_uses_verified_server_and_scopes_secret_to_target_child(self):
        command = ['opencode.exe']
        packet = 'Literal A & B % TEST\n{"marker":"A17"}\n'
        with patch.object(v2.subprocess, 'run', return_value=subprocess.CompletedProcess(command, 0, 'opencode v2.4.3\n')) as probe:
            args, env = v2.launch_args(command, packet)
        self.assertEqual(args, ['opencode.exe', '--server', self.url, '--prompt', packet])
        self.assertNotIn('fixture-password', json.dumps(args))
        self.assertNotIn(v2.PASSWORD_ENV, env)
        self.assertEqual(env['OPENCODE_PASSWORD'], 'fixture-password')
        self.assertIn('127.0.0.1', env['NO_PROXY'].split(','))
        self.assertNotIn(v2.PASSWORD_ENV, probe.call_args.kwargs['env'])

    def test_wrong_cli_version_and_invalid_explicit_path_cannot_launch(self):
        with patch.object(v2.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '1.19.6\n')):
            with self.assertRaisesRegex(h.HandoffError, 'V2 CLI'):
                v2.launch_args(['opencode.exe'], 'packet')
        with patch.dict(os.environ, {v2.EXECUTABLE_ENV: 'tool.exe'}), patch.object(v2.subprocess, 'run') as probe:
            self.assertIsNone(v2.launcher(['opencode.exe']))
            probe.assert_not_called()
        self.assertEqual(self.requests, [])

    def test_server_authentication_failure_leaves_the_session_unlaunched(self):
        self.payloads['/api/info'] = (401, {}, b'')
        with patch.object(v2, 'launcher', return_value=['verified.exe']), \
                self.assertRaisesRegex(h.HandoffError, 'authentication failed'):
            v2.launch_args(['verified.exe'], 'packet')
        self.assertEqual([path for path, _ in self.requests], ['/api/info'])

    @unittest.skipUnless(os.name == 'nt', 'Windows console launch')
    def test_windows_starts_v2_interactive_in_the_verified_source_folder(self):
        preview = {'packet': 'Short handoff', 'directory': str(self.project)}
        with patch('agent_tools.probe', return_value=(True, ['verified.exe'])), patch.object(v2.subprocess, 'run',
                return_value=subprocess.CompletedProcess([], 0, 'opencode v2.4.3\n')), patch('workbench.subprocess.Popen') as launch:
            launch.return_value.wait.side_effect = subprocess.TimeoutExpired('verified.exe', 0.35)
            workbench.launch_session(preview, 'opencode')
        self.assertEqual(launch.call_args.args[0], ['verified.exe', '--server', self.url, '--prompt', preview['packet']])
        self.assertEqual(launch.call_args.kwargs['cwd'], str(self.project))
        self.assertEqual(launch.call_args.kwargs['creationflags'], subprocess.CREATE_NEW_CONSOLE)
        self.assertFalse(launch.call_args.kwargs['shell'])
        self.assertNotIn(v2.PASSWORD_ENV, launch.call_args.kwargs['env'])
