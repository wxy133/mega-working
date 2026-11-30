from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import agent_sessions as sessions
import handoff as h
import workbench


class AgentSessionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / 'local project'
        self.project.mkdir()
        for name, value in {'CODEX_HOME': str(self.root), 'XDG_DATA_HOME': str(self.root), 'OPENCODE_DB': 'fixture.db',
                            'CLAUDE_CONFIG_DIR': str(self.root / 'claude')}.items():
            original = os.environ.get(name)
            if original is None:
                self.addCleanup(os.environ.pop, name, None)
            else:
                self.addCleanup(os.environ.__setitem__, name, original)
            os.environ[name] = value

    def claude_store(self, changed_directory=False):
        session_id = 'e2292835-ffa0-4272-ae3a-5a2abfbaba27'
        folder = self.root / 'claude' / 'projects' / 'encoded-directory'
        folder.mkdir(parents=True)
        path = folder / f'{session_id}.jsonl'

        def message(role, content, **extra):
            return {'type': role, 'message': {'role': role, 'content': content}, 'sessionId': session_id,
                    'cwd': str(self.project), **extra}

        records = [message('user', 'Initial parser request'), {'type': 'progress', 'text': 'x' * sessions.TAIL_LIMIT},
                   message('user', '<local-command-stdout>INTERNAL_ONLY</local-command-stdout>'),
                   message('user', 'Finish the Chinese fixture', cwd=str(self.root if changed_directory else self.project)),
                   message('assistant', [{'type': 'text', 'text': 'Needs one more test, key xai-not-a-real-key1234'},
                                         {'type': 'thinking', 'thinking': 'THINK_ONLY'},
                                         {'type': 'tool_use', 'input': {'query': 'TOOL_ONLY'}}]),
                   message('assistant', 'SIDE_ONLY', isSidechain=True),
                   message('user', 'SUMMARY_ONLY', isCompactSummary=True),
                   message('user', [{'type': 'tool_result', 'content': 'RESULT_ONLY'}])]
        path.write_text('\n'.join(map(json.dumps, records)) + '\n{"partial":', encoding='utf-8')
        return session_id, path

    def test_claude_reads_only_selected_bounded_main_conversation(self):
        session_id, path = self.claude_store()
        (path.parent / 'not-a-session.jsonl').write_text('{}', encoding='utf-8')
        self.assertEqual([card['id'] for card in sessions.list_sessions('claude')['sessions']], [session_id])
        preview = sessions.prepare('claude', session_id)
        self.assertEqual(preview['directory'], str(self.project))
        self.assertEqual(preview['request'], 'Finish the Chinese fixture')
        self.assertEqual(preview['report'], 'Needs one more test, key [redacted]')
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)
        for excluded in ('INTERNAL_ONLY', 'THINK_ONLY', 'TOOL_ONLY', 'SIDE_ONLY', 'SUMMARY_ONLY', 'RESULT_ONLY', 'xai-'):
            self.assertNotIn(excluded, preview['packet'])
        self.assertFalse(sessions.list_sessions('grok')['supported'])
        with self.assertRaises(h.HandoffError):
            sessions.prepare('claude', '../outside')

    def test_claude_rejects_inconsistent_worktree(self):
        session_id, _ = self.claude_store(changed_directory=True)
        with self.assertRaises(h.HandoffError):
            sessions.prepare('claude', session_id)

    def codex_store(self):
        rollouts = self.root / 'sessions'
        rollouts.mkdir()
        history = rollouts / 'session.jsonl'
        records = [
            {'type': 'response_item', 'payload': {'type': 'function_call_output', 'output': 'X' * (2 * sessions.TAIL_LIMIT)}},
            {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'Inspect the parser. API_KEY=do-not-copy-me'}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant', 'phase': 'final_answer',
                                                'content': [{'type': 'output_text', 'text': 'Parser inspected; verify one edge case.'}]}},
            {'type': 'response_item', 'payload': {'type': 'message', 'role': 'developer',
                                                'content': [{'type': 'input_text', 'text': 'INTERNAL_ONLY'}]}},
            {'type': 'response_item', 'payload': {'type': 'function_call_output', 'output': 'TOOL_OUTPUT_ONLY'}},
        ]
        history.write_text('\n'.join(map(json.dumps, records)) + '\n{"partial":', encoding='utf-8')
        outside = self.root / 'outside.jsonl'
        outside.write_text('{}', encoding='utf-8')
        with closing(sqlite3.connect(self.root / 'state_5.sqlite')) as db, db:
            db.execute('create table threads(id, title, cwd, updated_at, rollout_path, archived)')
            db.executemany('insert into threads values (?, ?, ?, ?, ?, ?)', [
                ('codex-1', 'Parser edge cases', str(self.project), 15, str(history), 0),
                ('archived', 'Old', str(self.project), 20, str(history), 1),
                ('missing', 'Missing', str(self.root / 'missing'), 30, str(history), 0),
                ('outside', 'Outside', str(self.project), 40, str(outside), 0),
            ])
        return history

    def opencode_store(self):
        directory = self.root / 'opencode'
        directory.mkdir()
        with closing(sqlite3.connect(directory / 'fixture.db')) as db, db:
            db.executescript('create table session(id, title, directory, time_updated, parent_id, time_archived); '
                             'create table message(id, session_id, time_created, data); '
                             'create table part(id, session_id, message_id, time_created, data);')
            db.executemany('insert into session values (?, ?, ?, ?, ?, ?)', [
                ('open-1', 'Formatter', str(self.project), 99, None, None),
                ('subtask', 'Subtask', str(self.project), 100, 'open-1', None),
            ])
            db.executemany('insert into message values (?, ?, ?, ?)', [
                (mid, 'open-1', index, json.dumps({'role': role})) for index, mid, role in
                [(1, 'first', 'user'), (2, 'older', 'assistant'), (3, 'latest', 'user'), (4, 'tools', 'assistant')]
            ])
            db.executemany('insert into part values (?, ?, ?, ?, ?)', [
                (str(index), 'open-1', mid, index, json.dumps(data)) for index, (mid, data) in enumerate([
                    ('older', {'type': 'text', 'text': 'Old reply'}),
                    ('latest', {'type': 'text', 'text': 'Finish formatting'}),
                    ('latest', {'type': 'text', 'text': 'SYNTHETIC_ONLY', 'synthetic': True}),
                    ('tools', {'type': 'tool', 'text': 'TOOL_ONLY'}),
                ])
            ])

    def test_codex_metadata_and_bounded_preview(self):
        self.codex_store()
        cards = sessions.list_sessions('codex')['sessions']
        self.assertEqual([item['id'] for item in cards], ['codex-1'])
        self.assertEqual(cards[0]['directory'], str(self.project))
        self.assertNotIn('packet', cards[0])
        preview = sessions.prepare('codex', 'codex-1')
        self.assertIn('Inspect the parser', preview['request'])
        self.assertIn('verify one edge case', preview['report'])
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)
        for secret in ('INTERNAL_ONLY', 'TOOL_OUTPUT_ONLY', 'do-not-copy-me'):
            self.assertNotIn(secret, preview['packet'])
        self.assertIsNone(json.loads(preview['packet'].splitlines()[-1])['git_now'])
        with self.assertRaises(h.HandoffError):
            sessions.prepare('codex', 'outside')

    def test_opencode_does_not_pass_the_old_reply_for_an_unanswered_turn(self):
        self.opencode_store()
        self.assertEqual([item['id'] for item in sessions.list_sessions('opencode')['sessions']], ['open-1'])
        preview = sessions.prepare('opencode', 'open-1')
        self.assertEqual(preview['request'], 'Finish formatting')
        self.assertEqual(preview['report'], '')
        self.assertNotIn('SYNTHETIC_ONLY', preview['packet'])
        self.assertNotIn('TOOL_ONLY', preview['packet'])
        self.assertFalse(sessions.list_sessions('trae')['supported'])

    def test_launch_reloads_same_preview_and_ignores_client_directory(self):
        self.opencode_store()
        ref = {'agent': 'opencode', 'id': 'open-1'}
        preview = workbench.mutate('session-preview', ref)
        with patch('workbench.launch_session') as launcher:
            with self.assertRaises(h.HandoffError):
                workbench.mutate('session-launch', {**ref, 'target': 'codex', 'stamp': 'stale'})
            launcher.assert_not_called()
            self.assertEqual(workbench.mutate('session-launch', {**ref, 'target': 'codex', 'stamp': preview['stamp'],
                                                                 'root': 'ignored'}), {'launched': True})
            launcher.assert_called_once_with(preview, 'codex')
