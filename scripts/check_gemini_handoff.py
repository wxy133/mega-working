"""Use real Gemini/OpenCode CLIs, a loopback Gemini stub and local Ollama."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from check_cross_agent import TARGET_ASK, saved_card
from check_opencode_handoff import CONFIG, MODEL, check, cli, session, workbench


FIXTURE_MODEL = 'gemini-2.5-flash'
FIXTURE_KEY = 'synthetic-local-key'
TEST_TASK = 'Check duplicate ID G61. Do not edit files.'


class GeminiFixture(BaseHTTPRequestHandler):
    def do_POST(self):
        route = self.path.split('?', 1)[0]
        size = int(self.headers.get('Content-Length', 0))
        if (route != f'/v1beta/models/{FIXTURE_MODEL}:streamGenerateContent' or not 0 < size <= 2 * 1024 * 1024
                or self.headers.get('x-goog-api-key') != FIXTURE_KEY):
            self.send_error(400)
            return
        self.rfile.read(size)
        result = {'candidates': [{'index': 0, 'content': {'role': 'model', 'parts': [{'text': 'PENDING'}]},
                                  'finishReason': 'STOP'}],
                  'usageMetadata': {'promptTokenCount': 24, 'candidatesTokenCount': 3, 'totalTokenCount': 27}}
        data = b'data: ' + json.dumps(result).encode('utf-8') + b'\n\n'
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def gemini_turn(command, project, text, resume=False):
    result = json.loads(cli(command, project, '--model', FIXTURE_MODEL, '--approval-mode', 'plan',
                            '--output-format', 'json', *(('--resume', 'latest') if resume else ()), '--prompt', text))
    check(result['response'] == 'PENDING' and result['stats']['tools']['totalCalls'] == 0,
          'Gemini did not use the loopback fixture exactly as expected.')
    return result['session_id']


def verify(bundle, opencode, long_request=False, packet_only=False):
    node = shutil.which('node')
    check(node, 'Node.js is needed to run the published Gemini CLI bundle.')
    with TemporaryDirectory(prefix='megaworking gemini ') as name, ThreadingHTTPServer(('127.0.0.1', 0), GeminiFixture) as server:
        root = Path(name).resolve()
        project = root / 'Synthetic Project with Spaces'
        project.mkdir()
        fixture = project / 'fixture.txt'
        original = b'Read-only synthetic fixture.\n'
        fixture.write_bytes(original)
        gemini_home = root / 'gemini home'
        settings = gemini_home / '.gemini' / 'settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'security': {'auth': {'selectedType': 'gemini-api-key'}},
                                        'telemetry': {'enabled': False}, 'general': {'enableAutoUpdate': False},
                                        'privacy': {'usageStatisticsEnabled': False}}), encoding='utf-8')
        config = root / 'opencode.json'
        config.write_text(json.dumps({**CONFIG, 'agent': {'handoff-target': {'mode': 'primary', 'temperature': 0,
            'prompt': 'Return only the requested JSON from the handoff evidence. Do not use tools.'}}}), encoding='utf-8')
        excluded = ('GEMINI_', 'GOOGLE_', 'CLOUDSDK_', 'VERTEX_', 'OPENCODE_', 'MEGAWORKING_', 'XDG_')
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith(excluded)}
        env.update({f'XDG_{kind}_HOME': str(root / kind.lower()) for kind in ('CONFIG', 'CACHE', 'DATA', 'STATE')})
        # This is a newly created synthetic workspace, never the caller's workspace.
        env.update(GEMINI_CLI_HOME=str(gemini_home), GEMINI_CLI_TRUST_WORKSPACE='true', GEMINI_API_KEY=FIXTURE_KEY,
                   GOOGLE_GEMINI_BASE_URL=f'http://127.0.0.1:{server.server_port}', NO_PROXY='127.0.0.1,localhost',
                   OPENCODE_CONFIG=str(config), OPENCODE_DISABLE_MODELS_FETCH='true', OPENCODE_DISABLE_AUTOUPDATE='true',
                   OPENCODE_DISABLE_AUTO_COMPACT='true', MEGAWORKING_HOME=str(root / 'megaworking'))
        gemini = [node, str(bundle)]
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.dict(os.environ, env, clear=True):
                versions = {'gemini': cli(gemini, root, '--version')}
                if not packet_only:
                    target = [str(opencode)]
                    versions['opencode'] = cli(target, root, '--version')
                    check(versions['opencode'].startswith('1.'), 'Pass an OpenCode V1 CLI for this check.')
                print(json.dumps({'versions': versions, 'geminiBackend': 'loopback stub',
                                  'receiverModel': None if packet_only else MODEL}), flush=True)
                source = gemini_turn(gemini, project, 'Run tests')
                data = {'agent': 'gemini', 'id': source}
                for count in (2, 3):
                    check(gemini_turn(gemini, project, 'Run tests', True) == source, 'Gemini did not resume the same session.')
                    skills = workbench.mutate('session-preview', data)['skills']
                    check(skills['best'] == count and bool(skills['items']) == (count == 3), 'Wrong Skill draft threshold.')
                task = ('Check duplicate ID G61.' + ' Synthetic background.' * 250 + ' Do not edit files.'
                        if long_request else TEST_TASK)
                for text in (task, 'Continue'):
                    check(gemini_turn(gemini, project, text, True) == source, 'Gemini did not resume the same session.')
                card = saved_card('gemini', source, project)
                preview = workbench.mutate('session-preview', data)
                packet = preview['packet']
                check(preview['directory'] == card['directory'] and preview['followUp'] and preview['bytes'] <= 6000,
                      'Follow-up or directory lost during handoff.')
                earlier = preview['earlierRequest']
                if long_request:
                    check(earlier.startswith('Check duplicate ID G61.') and '[middle omitted]' in earlier
                          and earlier.endswith('Do not edit files.'), 'The long task lost its opening or final constraint.')
                else:
                    check(earlier == TEST_TASK, 'Task lost during handoff.')
                check(all(text not in packet for text in ('<session_context>', FIXTURE_KEY, 'Run tests')),
                      'Unexpected setup text, repeated request or credential in the packet.')
                observation = {'packetBytes': preview['bytes'], 'longRequestTailRetained': long_request,
                               'skillThreshold': 3}
                if packet_only:
                    check({file.name: file.read_bytes() for file in project.iterdir()} == {fixture.name: original},
                          'Preview changed the test project.')
                    print(json.dumps({**observation, 'sourceDirectoryVerified': True, 'receiverRun': False}), flush=True)
                    return
                dest, reply, usage = session(target, project, 'handoff-target', packet + TARGET_ASK)
                saved_card('opencode', dest, project)
                saved_card('gemini', source, project)
                check(source != dest and {file.name: file.read_bytes() for file in project.iterdir()} == {fixture.name: original},
                      'Expected a new target session and an unchanged test project.')
                reply = json.loads(re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', reply))
                check(reply == {'id': 'G61', 'allow_edits': False} and reply['allow_edits'] is False,
                      'The local receiver missed a task fact.')
                print(json.dumps({**observation, 'sameDirectory': True, 'freshSession': True, 'facts': '2/2',
                                  'targetUsage': usage}), flush=True)
        finally:
            server.shutdown()
            thread.join(3)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('gemini_js', type=lambda path: Path(path).resolve(strict=True))
    parser.add_argument('opencode', nargs='?', type=lambda path: Path(path).resolve(strict=True))
    parser.add_argument('--long-request', action='store_true', help='Check a constraint at the end of a long request.')
    parser.add_argument('--packet-only', action='store_true', help='Verify the source packet without running a receiver model.')
    args = parser.parse_args()
    if not args.packet_only and not args.opencode:
        parser.error('Provide an OpenCode V1 executable or use --packet-only.')
    verify(args.gemini_js, args.opencode, args.long_request, args.packet_only)
