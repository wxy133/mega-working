from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import agent_sessions as sessions
import handoff as h
import routines
import workbench


class AgentSessionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / 'local project'
        self.project.mkdir()
        for name, value in {'CODEX_HOME': str(self.root), 'XDG_DATA_HOME': str(self.root), 'OPENCODE_DB': 'fixture.db',
                            'XDG_STATE_HOME': str(self.root), 'MEGAWORKING_OPENCODE_V2_URL': '',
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

    def test_claude_does_not_guess_an_unavailable_original_directory(self):
        session_id, path = self.claude_store()
        user = {'type': 'user', 'sessionId': session_id,
                'message': {'role': 'user', 'content': 'Inspect the synthetic fixture'}}
        for variant in ({}, {'cwd': 'relative/path'}, {'cwd': str(self.root / 'deleted project')}):
            with self.subTest(variant=variant):
                path.write_text(json.dumps({**user, **variant}) + '\n', encoding='utf-8')
                self.assertEqual(sessions.list_sessions('claude')['sessions'], [])
                with self.assertRaises(h.HandoffError):
                    sessions.prepare('claude', session_id)

    def test_claude_repeats_exclude_replay_compaction_and_subagent(self):
        session_id, path = self.claude_store()

        def event(uid, prompt, **extra):
            return {'type': 'user', 'uuid': uid, 'sessionId': session_id, 'cwd': str(self.project),
                    'message': {'role': 'user', 'content': prompt}, **extra}

        records = [event('a', 'Run tests'), {'type': 'system', 'subtype': 'compact_boundary'},
                   event('b', 'Run tests'), event('c', [{'type': 'text', 'text': 'Please run the test suite'}]),
                   event('c', 'Run tests'), event('side', 'Run tests', isSidechain=True),
                   event('d', 'Run tests for the parser')]
        path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
        preview = sessions.prepare('claude', session_id, with_skills=True)
        self.assertEqual(preview['skills']['best'], 2)
        self.assertEqual(preview['skills']['items'], [])
        records.append(event('e', '\u518d\u8dd1\u4e00\u904d\u6d4b\u8bd5'))
        path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
        self.assertEqual(sessions.prepare('claude', session_id, with_skills=True)['skills']['items'][0]['count'], 3)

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

    def opencode_prompts(self, prompts):
        with closing(sqlite3.connect(self.root / 'opencode' / 'fixture.db')) as db, db:
            last, = db.execute('SELECT max(time_created) FROM message').fetchone()
            for index, prompt in enumerate(prompts, start=max(9, last or 0) + 1):
                mid = f'routine-{index}'
                db.execute('INSERT INTO message VALUES (?, ?, ?, ?)', (mid, 'open-1', index, '{"role":"user"}'))
                parts = prompt if isinstance(prompt, list) else [{'type': 'text', 'text': prompt}]
                db.executemany('INSERT INTO part VALUES (?, ?, ?, ?, ?)', [
                    (f'{mid}-{i}', 'open-1', mid, index, json.dumps(part)) for i, part in enumerate(parts)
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

    def test_codex_follow_up_requires_verified_turn_in_same_directory(self):
        path = self.codex_store()

        def turn(uid, request, folder):
            return [{'type': 'turn_context', 'payload': {'turn_id': uid, 'cwd': str(folder)}},
                    {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': request}},
                    {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                     'content': [{'type': 'input_text', 'text': request}]}}]

        last = turn('latest', '\u7ee7\u7eed\u5427\u3002', self.project)
        earlier = 'Finish the JSON export fixture. API_KEY=fixture-secret'
        for cwd, boundary, expected in [
                (self.project, [], 'Finish the JSON export fixture. [redacted]'),
                (self.root, [], ''), (self.project, [{'type': 'compacted'}], '')]:
            with self.subTest(cwd=cwd, boundary=boundary):
                records = [*turn('previous', earlier, cwd), *boundary, *last]
                path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
                preview = sessions.prepare('codex', 'codex-1')
                self.assertTrue(preview['followUp'])
                self.assertEqual(preview['request'], '\u7ee7\u7eed\u5427\u3002')
                self.assertEqual(preview['earlierRequest'], expected)
                self.assertNotIn('fixture-secret', preview['packet'])

    def test_codex_long_request_keeps_goal_and_final_constraint_in_the_packet(self):
        path = self.codex_store()
        task = ('Check whether invoice P47 is duplicated. ' + '\u6570\u636e ' * 1800
                + 'API_KEY=fixture-secret Do not edit any files.')

        def scope(turn_id):
            return {'type': 'turn_context', 'payload': {'turn_id': turn_id, 'cwd': str(self.project)}}

        for representation in (
                {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': task}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                  'content': [{'type': 'input_text', 'text': task}]}}):
            for follow_up in (False, True):
                with self.subTest(kind=representation['type'], follow_up=follow_up):
                    records = [scope('previous'), representation]
                    if follow_up:
                        records += [scope('latest'), {'type': 'event_msg',
                                    'payload': {'type': 'user_message', 'message': 'Continue'}}]
                    path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
                    preview = sessions.prepare('codex', 'codex-1')
                    excerpt = preview['earlierRequest' if follow_up else 'request']
                    self.assertIn('Check whether invoice P47 is duplicated.', excerpt)
                    self.assertTrue(excerpt.endswith('[redacted] Do not edit any files.'))
                    self.assertEqual(excerpt.count('[middle omitted]'), 1)
                    self.assertLessEqual(h.byte_count(excerpt), sessions.EARLIER_REQUEST_LIMIT if follow_up else 950)
                    self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)
                    self.assertNotIn('fixture-secret', preview['packet'])

    def test_claude_follow_up_stops_at_boundary_or_changed_directory(self):
        session_id, path = self.claude_store()

        def user(prompt, folder):
            return {'type': 'user', 'sessionId': session_id, 'cwd': str(folder),
                    'message': {'role': 'user', 'content': prompt}}

        for middle, expected in [
                ([user('Check the backup manifest', self.project)], 'Check the backup manifest'),
                ([{'type': 'system', 'subtype': 'compact_boundary'}], ''),
                ([user('Other directory task', self.root)], '')]:
            with self.subTest(middle=middle):
                before = [user('Older task', self.project), *middle, user('Keep going', self.project)]
                path.write_text('\n'.join(map(json.dumps, before)), encoding='utf-8')
                preview = sessions.prepare('claude', session_id)
                self.assertTrue(preview['followUp'])
                self.assertEqual(preview['earlierRequest'], expected)
                self.assertNotIn('Other directory task', preview['packet'])

    def test_codex_counts_turns_not_duplicate_prompt_records(self):
        path = self.codex_store()

        def turn(uid, request, folder=None):
            return [{'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': uid}},
                    {'type': 'turn_context', 'payload': {'turn_id': uid, 'cwd': str(folder or self.project)}},
                    {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                     'content': [{'type': 'input_text', 'text': request}]}},
                    {'type': 'event_msg', 'payload': {'type': 'user_message', 'message': request}},
                    {'type': 'event_msg', 'payload': {'type': 'task_complete', 'turn_id': uid}}]

        records = [*turn('a', 'Run tests'), {'type': 'compacted'}, *turn('b', 'Run tests'),
                   *turn('c', 'Run tests'), *turn('c', 'Run tests'), *turn('alternate', 'Run tests', self.root),
                   *turn('scoped', 'Run tests for project X')]
        path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
        self.assertEqual(sessions.prepare('codex', 'codex-1', with_skills=True)['skills']['best'], 2)
        records.extend(turn('d', 'Please run the project tests'))
        records.pop(-2)  # Modern logs may record only the response item.
        path.write_text('\n'.join(map(json.dumps, records)), encoding='utf-8')
        self.assertEqual(sessions.prepare('codex', 'codex-1', with_skills=True)['skills']['items'][0]['count'], 3)

    def test_opencode_skill_draft_does_not_extend_packet_and_saves_once(self):
        self.opencode_store()
        self.assertEqual(h.git(self.project, 'init', '-q').returncode, 0)
        self.opencode_prompts(['Run tests', 'Run the project tests', 'Please run the test suite.',
                               'Do not run tests', 'Run tests for module A',
                               [{'type': 'text', 'text': 'Run tests'}, {'type': 'file', 'name': 'attachment'}],
                               [{'type': 'text', 'text': 'Run tests', 'synthetic': True}]])
        ref = {'agent': 'opencode', 'id': 'open-1'}
        preview = workbench.mutate('session-preview', ref)
        draft, = preview['skills']['items']
        self.assertEqual((draft['key'], draft['count'], draft['state']), ('run-tests', 3, 'draft'))
        self.assertEqual(preview['packet'], sessions.prepare('opencode', 'open-1')['packet'])
        self.assertNotIn(draft['text'], preview['packet'])
        path = self.project / draft['path']
        self.assertFalse(path.exists())
        data = {**ref, 'key': 'run-tests', 'stamp': preview['stamp'], 'root': str(self.root), 'text': 'untrusted'}
        with self.assertRaises(h.HandoffError):
            workbench.mutate('session-save-skill', {**data, 'stamp': 'stale'})
        with self.assertRaises(h.HandoffError):
            workbench.mutate('session-save-skill', {**data, 'key': 'build-project'})
        self.assertFalse(path.exists())
        self.assertEqual(workbench.mutate('session-save-skill', data), {'state': 'saved'})
        self.assertEqual(path.read_text(encoding='utf-8'), routines.skill_content('run-tests'))
        self.assertFalse((self.root / draft['path']).exists())
        self.assertFalse((self.project / '.opencode').exists())
        path.write_text('User edits\n', encoding='utf-8')
        updated = workbench.mutate('session-preview', ref)
        self.assertEqual(updated['skills']['items'][0]['state'], 'existing')
        self.assertEqual(workbench.mutate('session-save-skill', {**data, 'stamp': updated['stamp']}), {'state': 'existing'})
        self.assertEqual(path.read_text(encoding='utf-8'), 'User edits\n')

    def test_opencode_repeat_scan_is_bounded_to_newest_user_turns(self):
        self.opencode_store()
        self.opencode_prompts(['Run tests'] * 3 + ['Other task'] * sessions.ROUTINE_WINDOW)
        self.assertEqual(sessions.prepare('opencode', 'open-1', with_skills=True)['skills']['best'], 0)

    def test_opencode_does_not_pass_the_old_reply_for_an_unanswered_turn(self):
        self.opencode_store()
        self.assertEqual([item['id'] for item in sessions.list_sessions('opencode')['sessions']], ['open-1'])
        preview = sessions.prepare('opencode', 'open-1')
        self.assertEqual(preview['request'], 'Finish formatting')
        self.assertEqual(preview['report'], '')
        self.assertNotIn('SYNTHETIC_ONLY', preview['packet'])
        self.assertNotIn('TOOL_ONLY', preview['packet'])
        self.assertFalse(sessions.list_sessions('grok')['supported'])

    def test_opencode_latest_follow_up_uses_one_previous_request_not_old_reply(self):
        self.opencode_store()
        self.opencode_prompts(['Rewrite importer', 'Check duplicate fixture', 'Continue', 'Please continue.'])
        ref = {'agent': 'opencode', 'id': 'open-1'}
        preview = workbench.mutate('session-preview', ref)
        self.assertTrue(preview['followUp'])
        self.assertEqual(preview['request'], 'Please continue.')
        self.assertEqual(preview['earlierRequest'], 'Check duplicate fixture')
        self.assertEqual(preview['report'], '')
        self.assertNotIn('Rewrite importer', preview['packet'])
        self.assertNotIn('Old reply', preview['packet'])
        payload = json.loads(preview['packet'].splitlines()[-1])
        self.assertEqual(payload['earlier_user_request_unverified'], preview['earlierRequest'])
        with patch('workbench.launch_session') as launch:
            workbench.mutate('session-launch', {**ref, 'target': 'codex', 'stamp': preview['stamp']})
            self.assertEqual(launch.call_args.args[0]['packet'], preview['packet'])

    def test_opencode_follow_up_stops_at_recent_window_and_compaction(self):
        self.opencode_store()
        self.opencode_prompts(['Inspect missed record'] + ['Continue'] * (sessions.FOLLOW_UP_LOOKBACK + 1))
        preview = sessions.prepare('opencode', 'open-1')
        self.assertTrue(preview['followUp'])
        self.assertEqual(preview['earlierRequest'], '')
        self.opencode_prompts(['Fix import', [{'type': 'compaction', 'auto': True}], 'Continue'])
        preview = sessions.prepare('opencode', 'open-1')
        self.assertEqual(preview['earlierRequest'], '')
        self.assertNotIn('Fix import', preview['packet'])

    def test_context_not_added_when_latest_has_scope_or_attachment(self):
        self.opencode_store()
        self.opencode_prompts(['Old task', 'Continue the parser refactor'])
        preview = sessions.prepare('opencode', 'open-1')
        self.assertFalse(preview['followUp'])
        self.assertEqual(preview['earlierRequest'], '')
        self.opencode_prompts(['Old task', 'Continue the parser refactor',
                               [{'type': 'text', 'text': 'Continue'}, {'type': 'file', 'name': 'fixture'}]])
        preview = sessions.prepare('opencode', 'open-1')
        self.assertFalse(preview['followUp'])
        self.assertEqual(preview['earlierRequest'], '')

    def test_optional_earlier_request_never_displaces_required_packet_fields(self):
        card = {'title': 'Fixture', 'directory': str(self.project)}
        base = sessions.preview_packet('codex', card, 'Continue', '', None, ['x' * 5100])
        preview = sessions.preview_packet('codex', card, 'Continue', '', None, ['x' * 5100],
                                          earlier='\\' * sessions.EARLIER_REQUEST_LIMIT, follow_up=True)
        self.assertEqual(preview['packet'], base['packet'])
        self.assertEqual(preview['stamp'], base['stamp'])
        self.assertEqual(preview['earlierRequest'], '')
        self.assertTrue(preview['followUp'])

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
            launcher.assert_called_once_with({key: value for key, value in preview.items() if key != 'skills'}, 'codex')

    def test_read_only_handoff_requires_recheck_when_git_summary_matches(self):
        def git(*args):
            subprocess.run(['git', *args], cwd=self.project, check=True, capture_output=True)

        git('init', '-b', 'main')
        fixture = self.project / 'sample.csv'
        fixture.write_bytes(b'id\nA17\n')
        git('add', '--', 'sample.csv')
        git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
            'commit', '--no-gpg-sign', '-m', 'Fixture')
        fixture.write_bytes(b'id\nA17\nB17\n')
        _, before, _ = sessions.git_details(self.project)
        fixture.write_bytes(b'id\nA17\nA17\n')
        _, after, _ = sessions.git_details(self.project)
        self.assertEqual(before, after)
        self.assertEqual(after['changes'], 1)

        card = {'title': 'Read-only duplicate check', 'directory': str(self.project)}
        report = 'Previous review found no duplicate ID.'
        preview = sessions.preview_packet('opencode', card, 'Check sample.csv again; do not edit.', report, after, [])
        instruction, payload = preview['packet'].splitlines()
        self.assertIn('Recheck current files before relying on old results, even if Git status matches.', instruction)
        self.assertEqual(json.loads(payload)['source_agent_report_unverified'], report)
        self.assertNotIn('A17', preview['packet'])
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)

    def test_review_notes_are_optional_transient_and_bound_to_launch_stamp(self):
        self.opencode_store()
        ref = {'agent': 'opencode', 'id': 'open-1'}
        base = workbench.mutate('session-preview', ref)
        self.assertEqual(workbench.mutate('session-preview', {**ref, 'notes': {'decisions': ' '}}), base)
        notes = {'decisions': '\u4fdd\u7559 API', 'evidence': 'Run tests'}
        preview = workbench.mutate('session-preview', {**ref, 'notes': {**notes, 'decisions': f" {notes['decisions']} "}})
        packet_data = json.loads(preview['packet'].splitlines()[1])
        self.assertEqual(packet_data.pop('user_handoff_notes_unverified'), notes)
        self.assertEqual(packet_data, json.loads(base['packet'].splitlines()[1]))
        self.assertEqual(preview['bytes'], h.byte_count(preview['packet']))
        self.assertNotEqual(preview['stamp'], base['stamp'])
        self.assertEqual(preview['skills'], base['skills'])
        self.assertEqual(workbench.mutate('session-preview', ref), base)
        with patch('workbench.launch_session') as launcher:
            for altered in ({'notes': {}}, {'notes': {**notes, 'evidence': 'Different'}}, {'stamp': base['stamp']}):
                with self.subTest(altered=altered), self.assertRaises(h.HandoffError):
                    workbench.mutate('session-launch', {**ref, 'notes': notes, 'target': 'codex',
                                                        'stamp': preview['stamp'], **altered})
            launcher.assert_not_called()
            workbench.mutate('session-launch', {**ref, 'notes': notes, 'target': 'codex', 'stamp': preview['stamp']})
            self.assertEqual(launcher.call_args.args[0]['packet'], preview['packet'])
            self.assertEqual(launcher.call_args.args[0]['directory'], str(self.project))

    def test_review_notes_reject_unknown_fields_credentials_and_invalid_text(self):
        self.opencode_store()
        for value in (None, [], {'unknown': 'text'}, {'decisions': 1}, {'evidence': None},
                      {'decisions': 'line\nline'}, {'decisions': '\ud800'}, {'evidence': '\u5b57' * 201},
                      {'evidence': 'password=not-a-real-password'}, {'evidence': '-----BEGIN PRIVATE KEY-----'}):
            with self.subTest(value=value), self.assertRaises(h.HandoffError):
                workbench.mutate('session-preview', {'agent': 'opencode', 'id': 'open-1', 'notes': value})
        self.assertEqual(sessions.normalize_handoff_notes({'decisions': '\u5b57' * 200}), {'decisions': '\u5b57' * 200})

    def test_over_budget_notes_fail_without_truncation(self):
        card = {'title': 'Fixture', 'directory': str(self.project)}
        args = ('codex', card, 'Continue', 'Unverified source report', None)
        overhead = sessions.preview_packet(*args, [''])['bytes']
        pins = ['x' * (h.PROMPT_LIMIT - overhead - 100)]
        earlier = 'x' * 52
        notes = {'decisions': 'No API migration'}
        self.assertEqual(sessions.preview_packet(*args, pins, earlier=earlier)['earlierRequest'], earlier)
        preview = sessions.preview_packet(*args, pins, earlier=earlier, handoff_notes=notes)
        self.assertFalse(preview['earlierRequest'])
        self.assertEqual(json.loads(preview['packet'].splitlines()[1])['user_handoff_notes_unverified'], notes)
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)
        with self.assertRaisesRegex(h.HandoffError, '缩短或清空'):
            sessions.preview_packet(*args, pins, handoff_notes={'evidence': '\u5b57' * 200})
