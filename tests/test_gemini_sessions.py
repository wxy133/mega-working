import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import agent_sessions as sessions
import handoff as h


SESSION = 'eee0d814-b686-4d7a-a674-bdbeec0bf39b'
NAME = 'session-2026-11-30T06-48-eee0d814.jsonl'


def user(mid, text):
    return {'id': mid, 'type': 'user', 'content': [{'text': text}]}


class GeminiSessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.project = self.root / 'Project with Spaces'
        self.project.mkdir()
        for name, value in {'GEMINI_CLI_HOME': self.root, 'MEGAWORKING_HOME': self.root / 'data'}.items():
            original = os.environ.get(name)
            if original is None:
                self.addCleanup(os.environ.pop, name, None)
            else:
                self.addCleanup(os.environ.__setitem__, name, original)
            os.environ[name] = str(value)
        self.slug = self.root / '.gemini' / 'tmp' / 'project-with-spaces'
        (self.slug / 'chats').mkdir(parents=True)
        self.marker = self.slug / '.project_root'
        self.marker.write_text(os.path.normcase(str(self.project)), encoding='utf-8')
        self.path = self.slug / 'chats' / NAME
        self.header = {'sessionId': SESSION, 'projectHash': hashlib.sha256(str(self.project).encode('utf-8')).hexdigest(),
                       'kind': 'main'}

    def write(self, *records):
        self.path.write_text('\n'.join(map(json.dumps, (self.header, *records))) + '\n', encoding='utf-8')

    def test_verified_project_metadata_and_only_recent_main_text_enter_the_packet(self):
        self.write(user('setup', '<session_context>SETUP_ONLY</session_context>'), user('first', 'Old research'),
                   {'type': 'info', 'content': 'G' * (2 * sessions.TAIL_LIMIT)},
                   user('active', 'Check duplicate ID G61. Do not edit files.'), user('follow', 'Continue'),
                   {'id': 'a', 'type': 'gemini', 'content': 'PENDING token=fixture-secret',
                    'thoughts': ['THINK_ONLY'], 'toolCalls': [{'result': 'TOOL_ONLY'}]},
                   {'$set': {'lastUpdated': '2026-11-30T06:48:43.178Z'}})
        result = sessions.list_sessions('gemini')
        self.assertEqual([card['id'] for card in result['sessions']], [SESSION])
        self.assertEqual(result['sessions'][0]['title'], 'Old research')
        preview = sessions.prepare('gemini', SESSION)
        self.assertEqual(preview['directory'], str(self.project))
        self.assertEqual(preview['earlierRequest'], 'Check duplicate ID G61. Do not edit files.')
        self.assertEqual(preview['report'], 'PENDING [redacted]')
        self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)
        for forbidden in ('SETUP_ONLY', 'Old research', 'THINK_ONLY', 'TOOL_ONLY', 'fixture-secret'):
            self.assertNotIn(forbidden, preview['packet'])
        self.assertFalse(sessions.list_sessions('antigravity')['supported'])

    def test_invalid_binding_and_subagent_sessions_are_not_launchable(self):
        for field, value in (('projectHash', '0' * 64), ('kind', 'subagent'), ('sessionId', 'foreign')):
            with self.subTest(field=field):
                original = self.header[field]
                self.header[field] = value
                self.write(user('1', 'Test task'))
                self.assertEqual(sessions.list_sessions('gemini')['sessions'], [])
                with self.assertRaises(h.HandoffError):
                    sessions.prepare('gemini', SESSION)
                self.header[field] = original
        self.write(user('1', 'Test task'))
        self.marker.write_text(str(self.root), encoding='utf-8')
        self.assertEqual(sessions.list_sessions('gemini')['sessions'], [])
        with self.assertRaises(h.HandoffError):
            sessions.prepare('gemini', '../outside')

    def test_long_plain_request_retains_tail_in_current_and_follow_up_packets(self):
        task = ('Check duplicate ID G61. ' + '\u80cc\u666f' * 2800
                + ' token=fixture-secret Do not edit files.')
        for following, field, limit in (((), 'request', 950),
                                        ((user('follow', 'Continue'),), 'earlierRequest', sessions.EARLIER_REQUEST_LIMIT)):
            with self.subTest(field=field):
                self.write(user('task', task), *following)
                preview = sessions.prepare('gemini', SESSION)
                excerpt = preview[field]
                self.assertTrue(excerpt.startswith('Check duplicate ID G61.'))
                self.assertIn(sessions.REQUEST_GAP, excerpt)
                self.assertTrue(excerpt.endswith('[redacted] Do not edit files.'))
                self.assertNotIn('fixture-secret', preview['packet'])
                self.assertLessEqual(h.byte_count(excerpt), limit)
                self.assertLessEqual(preview['bytes'], h.PROMPT_LIMIT)

    def test_long_request_tail_is_not_used_with_an_attachment_or_an_incomplete_excerpt(self):
        task = 'Check duplicate ID G61. ' + 'background ' * 600 + 'Do not edit files.'
        attachment = user('attachment', task)
        attachment['content'].append({'fileData': {'fileUri': 'file:///synthetic'}})
        oversized = user('oversized', task + ('x' * sessions.RAW_TEXT_LIMIT) + 'Do not edit files.')
        for message in (attachment, oversized):
            with self.subTest(message=message['id']):
                self.write(message)
                preview = sessions.prepare('gemini', SESSION)
                self.assertNotIn(sessions.REQUEST_GAP, preview['request'])
                self.assertNotIn('Do not edit files.', preview['request'])

    def test_skills_use_three_distinct_unattached_requests_from_the_active_history(self):
        message = user('attachment', 'Run tests')
        message['content'].append({'fileData': {'fileUri': 'file:///synthetic'}})
        prefix = [user('removed', 'Run tests'), {'$rewindTo': 'old'}, user('first', 'Run tests'),
                  user('first', 'Run tests'), user('second', 'Please run the tests'), message]
        self.write(*prefix)
        preview = sessions.prepare('gemini', SESSION, with_skills=True)
        self.assertEqual(preview['skills']['best'], 2)
        self.assertEqual(preview['skills']['items'], [])
        self.write(*prefix, user('third', 'Run tests'))
        preview = sessions.prepare('gemini', SESSION, with_skills=True)
        self.assertEqual(preview['skills']['items'][0]['count'], 3)
        self.assertFalse((self.project / '.agents').exists())

    def test_rewinds_and_mutation_records_do_not_resurrect_removed_turns(self):
        self.write(user('old', 'REMOVED_TASK'), {'$rewindTo': 'old'}, user('deleted', 'DELETED_TASK'),
                   user('active', 'OUTDATED_TASK'), user('follow', 'Continue'),
                   {'$patch': {'removeIds': ['deleted'], 'updates': [{'id': 'active', 'content': 'Active task'}]}})
        preview = sessions.prepare('gemini', SESSION)
        self.assertEqual(preview['earlierRequest'], 'Active task')
        for forbidden in ('REMOVED_TASK', 'DELETED_TASK', 'OUTDATED_TASK'):
            self.assertNotIn(forbidden, preview['packet'])
        self.write(user('old', 'REMOVED_TASK'), {'$rewindTo': 'old'}, user('follow', 'Continue'))
        self.assertEqual(sessions.prepare('gemini', SESSION)['earlierRequest'], '')
