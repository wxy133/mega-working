"""Verify a bounded handoff using real OpenCode V2 and local Ollama."""

import argparse
from base64 import b64encode
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.run import CONFIG, MODEL
from check_opencode_handoff import check
import handoff as h
import opencode_v2
import workbench


def session(exe, project, env, url, message, *options):
    cmd = [str(exe), 'run', '--server', url, '--format', 'json', '--model', f'local-handoff/{MODEL}', *options]
    result = subprocess.run(cmd, cwd=project, env=env, input=message, capture_output=True,
                            encoding='utf-8', errors='replace', timeout=120)
    check(not result.returncode, f'OpenCode run failed: {result.stderr[-1000:]}')
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
    finishes = [event for event in events if event['type'] == 'step_finish']
    check(finishes and not any(event['type'] == 'error' for event in events), 'OpenCode did not finish a model step.')
    answer = ''.join(event['part']['text'] for event in events if event['type'] == 'text').strip()
    return finishes[-1]['sessionID'], answer, finishes[-1]['part']['tokens']


def wait_for_server(server, url, password, pid):
    auth = b64encode(f'opencode:{password}'.encode()).decode('ascii')
    opener = build_opener(ProxyHandler({}))
    req = Request(url + '/api/info', headers={'Authorization': f'Basic {auth}'})
    for _ in range(80):
        check(server is None or server.poll() is None, 'OpenCode serve exited before becoming ready.')
        try:
            with opener.open(req, timeout=1) as reply:
                info = json.load(reply)
            check(info['version'].startswith('2.') and info['pid'] == pid, 'Unexpected OpenCode server identity.')
            try:
                with opener.open(url + '/api/session', timeout=1):
                    raise RuntimeError('The private test server accepted a request without the password.')
            except HTTPError as exc:
                check(exc.code == 401, 'Unexpected response from the private test server.')
            return info['version']
        except (URLError, TimeoutError) as exc:
            if isinstance(exc, HTTPError):
                raise
        time.sleep(0.25)
    raise RuntimeError('The isolated OpenCode server did not start.')


def interactive_handoff(source, project, preview):
    from winpty import PtyProcess

    client = opencode_v2.active_client()
    check(client is not None, 'No verified OpenCode V2 service is available.')
    consoles = []

    def drain(pty):
        try:
            while pty.isalive():
                pty.read(8192)
        except (EOFError, OSError):
            pass

    def console(args, cwd, env, creationflags, shell):
        check(creationflags == subprocess.CREATE_NEW_CONSOLE and not shell, 'Launch must require a direct console.')
        pty = PtyProcess.spawn(args, cwd=str(cwd), env=env, dimensions=(32, 120))
        reader = Thread(target=drain, args=(pty,), daemon=True)
        reader.start()
        consoles.append((pty, reader))

        def wait(timeout):
            if pty.isalive():
                raise subprocess.TimeoutExpired(args[0], timeout)
            return pty.exitstatus

        return SimpleNamespace(wait=wait)

    runner = SimpleNamespace(Popen=console, CREATE_NEW_CONSOLE=subprocess.CREATE_NEW_CONSOLE,
                             TimeoutExpired=subprocess.TimeoutExpired)
    current = {card['id'] for card in client.sessions(20)}
    try:
        with patch.object(workbench, 'subprocess', runner):
            response = workbench.mutate('session-launch', {'agent': 'opencode', 'id': source, 'target': 'opencode',
                                                           'stamp': preview['stamp']})
        check(response['launched'] and len(consoles) == 1, 'No interactive console started.')
        for _ in range(160):
            check(consoles[0][0].isalive(), 'OpenCode interactive console exited unexpectedly.')
            for card in client.sessions(20):
                if card['id'] in current:
                    continue
                messages = client.messages(card['id'])
                answer = next((message for message in messages if message.get('type') == 'assistant'
                               and message.get('time', {}).get('completed')), None)
                if not answer:
                    continue
                check(card['location']['directory'] == str(project), 'Interactive session opened the wrong directory.')
                user = next((message for message in messages if message.get('type') == 'user'), {})
                check(user.get('text') == preview['packet'], 'Interactive session did not receive the original short packet.')
                result = ''.join(block['text'] for block in answer['content'] if block.get('type') == 'text')
                return card['id'], result, answer['tokens']
            time.sleep(.5)
        raise RuntimeError('No new interactive session completed on the configured server.')
    finally:
        for pty, reader in consoles:
            pty.close(force=True)
            reader.join(2)


def run(exe, interactive=False, managed=False):
    with TemporaryDirectory(prefix='mw opencode v2 ') as name:
        root = Path(name).resolve()
        db = root / 'v2.db'
        project = root / 'project with spaces'
        project.mkdir()
        config = root / 'opencode.json'
        agent = {'mode': 'primary', 'temperature': 0}
        config.write_text(json.dumps({**CONFIG, 'model': f'local-handoff/{MODEL}', 'default_agent': 'handoff-target', 'agent': {
            'handoff-source': {**agent, 'prompt': 'Always reply PENDING. Never use any tools or run any tasks.'},
            'handoff-target': {**agent, 'prompt': 'Use only the handoff notes. Return a JSON object with id '
                                               'and allow_edits based on the earlier duplicate-ID request. No tools.'},
        }}), encoding='utf-8')
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(('OPENCODE_', 'MEGAWORKING_OPENCODE_', 'XDG_'))}
        env.update({f'XDG_{kind}_HOME': str(root / kind.lower()) for kind in ('DATA', 'CONFIG', 'CACHE', 'STATE')})
        password = secrets.token_hex(24)
        env.update(OPENCODE_CONFIG=str(config), OPENCODE_DB=str(db),
                   PATH=str(exe.parent) + os.pathsep + env.get('PATH', ''),
                   OPENCODE_DISABLE_AUTOUPDATE='true', OPENCODE_DISABLE_MODELS_FETCH='true')
        db_path = subprocess.check_output([str(exe), 'debug', 'paths', 'db'], cwd=project, env=env,
                                          encoding='utf-8', timeout=10).strip()
        check(Path(db_path).resolve() == db, 'OpenCode is not configured to use the isolated database.')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        url = f'http://127.0.0.1:{port}'
        server = None
        options = {}
        try:
            if managed:
                def service(*args):
                    return subprocess.check_output([str(exe), 'service', *args], cwd=project, env=env,
                                                   encoding='utf-8', timeout=25).strip()
                service('set', 'port', str(port))
                service('start')
                check(service('status') == url, 'OpenCode did not register the expected managed endpoint.')
                registration = Path(env['XDG_STATE_HOME']) / 'opencode' / 'service.json'
                record = json.loads(registration.read_text(encoding='utf-8'))
                password, pid = record['password'], record['pid']
                check(bool(password), 'OpenCode did not create a private managed service.')
            else:
                options = {opencode_v2.URL_ENV: url, opencode_v2.PASSWORD_ENV: password,
                           opencode_v2.EXECUTABLE_ENV: str(exe)}
                server = subprocess.Popen([str(exe), 'serve', '--hostname', '127.0.0.1', '--port', str(port)], cwd=project,
                                          env={**env, 'OPENCODE_PASSWORD': password}, stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
                pid = server.pid
            fixture_env = {**env, 'OPENCODE_PASSWORD': password}
            version = wait_for_server(server, url, password, pid)
            with patch.dict(os.environ, {**env, **options, 'MEGAWORKING_HOME': str(root / 'megaworking')}, clear=True):
                initial = workbench.mutate('sessions', {'agent': 'opencode'})
                check(initial.get('backend') == 'opencode-v2' and not initial['sessions'],
                      'The managed service is not selected or is not empty.')
                check(db.is_file(), 'The isolated OpenCode database was not created.')
                source_opts = ['--agent', 'handoff-source']
                source, _, _ = session(exe, project, fixture_env, url, 'Run tests', *source_opts, '--title', 'Synthetic V2 source')
                data = {'agent': 'opencode', 'id': source}
                for count in (2, 3):
                    session(exe, project, fixture_env, url, 'Run tests', *source_opts, '--session', source)
                    result = workbench.mutate('session-preview', data)['skills']
                    check(result['best'] == count and bool(result['items']) == (count == 3), 'Unexpected Skill threshold.')
                session(exe, project, fixture_env, url, 'Inspect duplicate ID A17 next. Do not edit files.', *source_opts,
                        '--session', source)
                session(exe, project, fixture_env, url, 'Continue', *source_opts, '--session', source)
                cards = workbench.mutate('sessions', {'agent': 'opencode'})['sessions']
                check(len(cards) == 1 and cards[0]['id'] == source, 'Synthetic source is not the only listed session.')
                preview = workbench.mutate('session-preview', data)
                packet = preview['packet']
                check(preview['directory'] == str(project) and cards[0]['directory'] == str(project), 'Original folder was lost.')
                check(preview['followUp'] and 'A17' in preview['earlierRequest'], 'The prior task was not recovered.')
                check('Run tests' not in packet and password not in packet and preview['bytes'] <= h.PROMPT_LIMIT,
                      'History, password or excessive text in handoff.')
                check(not (project / '.agents').exists(), 'Preview wrote a Skill before confirmation.')
                if interactive:
                    target, answer, tokens = interactive_handoff(source, project, preview)
                else:
                    target, answer, tokens = session(exe, project, fixture_env, url, packet, '--agent', 'handoff-target',
                                                     '--title', 'Synthetic V2 recipient')
                answer = answer.strip()
                answer = re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', answer)
                check(json.loads(answer) == {'id': 'A17', 'allow_edits': False}, f'Expected 2 task facts, got {answer!r}.')
                cards = workbench.mutate('sessions', {'agent': 'opencode'})['sessions']
                check(target != source and any(c['id'] == target and c['directory'] == str(project) for c in cards),
                      'Target did not start a fresh session in the original directory.')
                print(json.dumps({'openCode': version, 'model': MODEL, 'newSession': True, 'sameFolder': True,
                                  'managed': managed, 'interactive': interactive, 'facts': '2/2', 'packetBytes': preview['bytes'],
                                  'lastStepTokens': tokens}))
        finally:
            if managed:
                service('stop')
            elif server is not None:
                if server.poll() is None:
                    server.terminate()
                server.wait(timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('opencode', type=Path)
    parser.add_argument('--interactive', action='store_true', help='Verify the Windows TUI using optional pywinpty.')
    parser.add_argument('--managed', action='store_true', help='Verify automatic discovery of an isolated managed service.')
    args = parser.parse_args()
    if args.interactive and os.name != 'nt':
        parser.error('--interactive requires Windows and pywinpty')
    run(args.opencode.resolve(strict=True), args.interactive, args.managed)
