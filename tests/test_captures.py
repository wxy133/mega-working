from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import agent_sessions as sessions
import captures
import handoff as h
import workbench


class CaptureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.folder = self.base / 'non-git project'
        self.folder.mkdir()
        original = os.environ.get('MEGAWORKING_HOME')
        if original is None:
            self.addCleanup(os.environ.pop, 'MEGAWORKING_HOME', None)
        else:
            self.addCleanup(os.environ.__setitem__, 'MEGAWORKING_HOME', original)
        os.environ['MEGAWORKING_HOME'] = str(self.base / 'store')

    def cli(self, *args, task=None):
        return subprocess.run([sys.executable, str(h.APP), 'capture', 'trae', *args], cwd=self.folder,
                              input=h.compact(task).encode('utf-8') if task else b'', capture_output=True, timeout=20)

    def test_cli_to_star_map_to_original_non_git_folder(self):
        task = {'goal': '\u4fee\u590d\u5bfc\u51fa', 'next': 'Run export tests', 'avoid': ['No API changes']}
        self.assertFalse(captures.store_path().exists())
        self.assertEqual(sessions.list_sessions('trae'), {'supported': True, 'sessions': []})
        result = self.cli(task=task)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', 'replace'))
        card, = workbench.mutate('sessions', {'agent': 'trae'})['sessions']
        self.assertEqual(card['directory'], str(self.folder))
        self.assertEqual(card['title'], task['goal'])
        self.assertNotIn('task', card)
        ref = {'agent': 'trae', 'id': card['id']}
        preview = workbench.mutate('session-preview', ref)
        self.assertLessEqual(preview['bytes'], 6000)
        data = json.loads(preview['packet'].splitlines()[1])
        self.assertEqual(data['user_selected_checkpoint_unverified']['avoid'], task['avoid'])
        self.assertIsNone(data['git_now'])
        self.assertFalse(preview['skills']['items'])
        notes = {'evidence': 'Verify export tests in this folder'}
        with_notes = workbench.mutate('session-preview', {**ref, 'notes': notes})
        self.assertEqual(json.loads(with_notes['packet'].splitlines()[1])['user_handoff_notes_unverified'], notes)
        self.assertEqual(workbench.mutate('session-preview', ref), preview)
        with patch('workbench.launch_session') as launcher:
            self.assertEqual(workbench.mutate('session-launch', {**ref, 'target': 'codex', 'stamp': with_notes['stamp'],
                                                                 'root': str(self.base), 'notes': notes}), {'launched': True})
            self.assertEqual(launcher.call_args.args[0]['directory'], str(self.folder))
            self.assertEqual(launcher.call_args.args[0]['packet'], with_notes['packet'])
        self.assertEqual(self.cli('--clear').returncode, 0)
        self.assertFalse(sessions.list_sessions('trae')['sessions'])
        with self.assertRaises(h.HandoffError):
            workbench.mutate('session-preview', ref)

    def test_replacement_validates_payload_and_expires_old_stamp(self):
        first = {'goal': 'Old task', 'next': 'Check the test'}
        sessions.capture_trae(self.folder, first)
        card, = sessions.list_sessions('trae')['sessions']
        before = sessions.prepare('trae', card['id'])
        for task in ({'goal': 'No next'}, {'goal': 'Full transcript', 'next': 'Do work', 'history': []},
                     {'goal': 'Too long', 'next': 'Z' * 800}, {'goal': 'Secret', 'next': 'api_key=do-not-store'}):
            with self.subTest(task=task['goal']):
                fail = self.cli(task=task)
                self.assertNotEqual(fail.returncode, 0)
                self.assertNotIn(b'do-not-store', fail.stderr)
                self.assertNotIn(b'Traceback', fail.stderr)
        self.assertEqual(sessions.prepare('trae', card['id'])['stamp'], before['stamp'])
        sessions.capture_trae(self.folder, {'goal': 'New task', 'next': 'New action'})
        same, = sessions.list_sessions('trae')['sessions']
        self.assertEqual(same['id'], card['id'])
        self.assertNotIn('Old task', sessions.prepare('trae', card['id'])['packet'])
        with patch('workbench.launch_session') as launcher, self.assertRaises(h.HandoffError):
            workbench.mutate('session-launch', {'agent': 'trae', 'id': card['id'], 'target': 'codex', 'stamp': before['stamp']})
        launcher.assert_not_called()

    def test_expiration_is_bounded_and_stale_directories_are_not_launchable(self):
        with patch('captures.LIMIT', 3), patch('captures.time.time_ns', side_effect=[1000000, 2000000, 3000000, 4000000]):
            for idx in range(4):
                folder = self.base / f'project-{idx}'
                folder.mkdir()
                sessions.capture_trae(folder, {'goal': f'Task {idx}', 'next': 'Run checks'})
            cards = sessions.list_sessions('trae')['sessions']
            self.assertEqual([card['title'] for card in cards], ['Task 3', 'Task 2', 'Task 1'])
            with closing(captures.connect(captures.store_path(), read_only=True)) as db:
                self.assertEqual(db.execute('SELECT count(*) FROM cards').fetchone()[0], 3)
            (self.base / 'project-3').rmdir()
            self.assertEqual(len(sessions.list_sessions('trae')['sessions']), 2)
            with self.assertRaises(h.HandoffError):
                sessions.prepare('trae', cards[0]['id'])

    @unittest.skipUnless(os.name == 'nt', 'Windows clipboard reader')
    def test_clipboard_supports_utf8_fenced_json_without_surfacing_clipboard_in_errors(self):
        goal = '\u4fee\u590d\u6d4b\u8bd5'
        blob = f'```json\r\n{{"goal":"{goal}","next":"Run checks"}}\r\n```'.encode('utf-8')
        with patch('captures.subprocess.run', return_value=subprocess.CompletedProcess([], 0, blob)) as ps:
            self.assertEqual(captures.read_clipboard()['goal'], goal)
            self.assertIn('Get-Clipboard -Raw', ps.call_args.args[0][-1])
        with patch('captures.subprocess.run', return_value=subprocess.CompletedProcess([], 3, b'')), \
                self.assertRaisesRegex(h.HandoffError, 'exceeds'):
            captures.read_clipboard()
