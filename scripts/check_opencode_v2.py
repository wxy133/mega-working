"""Verify a bounded handoff using real OpenCode V2 and local Ollama."""

import argparse
from base64 import b64encode
from collections import deque
from contextlib import closing, contextmanager, nullcontext
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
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
import agent_sessions
import agent_tools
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


@contextmanager
def launched_console(source, preview, target):
    from winpty import PtyProcess

    consoles = []
    output = deque(maxlen=64)

    def drain(pty):
        try:
            while pty.isalive():
                output.append(pty.read(8192))
        except (EOFError, OSError):
            pass

    def console(args, cwd, creationflags, shell, env=None):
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
    try:
        with patch.object(workbench, 'subprocess', runner):
            response = workbench.mutate('session-launch', {'agent': 'opencode', 'id': source, 'target': target,
                                                           'stamp': preview['stamp']})
        check(response['launched'] and len(consoles) == 1, 'No interactive console started.')
        yield consoles[0][0], output
    finally:
        for pty, reader in consoles:
            pty.close(force=True)
            reader.join(2)


def interactive_handoff(source, project, preview):
    client = opencode_v2.active_client()
    check(client is not None, 'No verified OpenCode V2 service is available.')
    current = {card['id'] for card in client.sessions(20)}
    with launched_console(source, preview, 'opencode') as (console, _):
        for _ in range(160):
            check(console.isalive(), 'OpenCode interactive console exited unexpectedly.')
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


def configure_codex(home, project):
    home.mkdir()
    (home / 'config.toml').write_text(f'''
model = {json.dumps(MODEL)}
model_provider = "local-fixture"
approval_policy = "never"
sandbox_mode = "read-only"
web_search = "disabled"
[model_providers.local-fixture]
name = "Isolated local fixture"
base_url = "http://127.0.0.1:11434/v1"
wire_api = "responses"
[projects.{json.dumps(str(project))}]
trust_level = "trusted"
[features]
apps = false
plugins = false
hooks = false
shell_tool = false
remote_plugin = false
''', encoding='utf-8')


def codex_handoff(source, project, preview):
    detected, command = agent_tools.probe('codex')
    check(agent_tools.launcher_state('codex', detected, command) == 'ready', 'Codex launcher is not ready.')
    version = subprocess.check_output([*command, '--version'], cwd=project, encoding='utf-8', timeout=10).strip()
    check(not workbench.mutate('sessions', {'agent': 'codex'})['sessions'], 'Codex store is not isolated.')

    def normalize(text):
        return text.replace('\r\n', '\n').rstrip('\n')

    def diagnostics(output):
        text = re.sub(r'\033(?:\[[0-?]*[ -/]*[@-~]|\][^\a]*\a)', '', ''.join(tuple(output)))
        lines = [line.strip() for line in text.splitlines() if re.search(r'[A-Za-z]{3,}', line)]
        return ' | '.join(lines)[-3000:]

    with launched_console(source, preview, 'codex') as (console, output):
        for _ in range(80):
            if not console.isalive():
                raise RuntimeError('Codex exited before verifying the handoff: ' + diagnostics(output))
            try:
                cards = workbench.mutate('sessions', {'agent': 'codex'})['sessions']
            except h.HandoffError as exc:
                if not isinstance(exc.__cause__, sqlite3.OperationalError) or str(exc.__cause__) != 'no such table: threads':
                    raise
                # The isolated store file can appear before Codex commits its schema.
                time.sleep(.5)
                continue
            for card in cards:
                with closing(agent_sessions.connection(agent_sessions.database('codex'))) as db:
                    row = agent_sessions.session_rows(db, 'codex', card['id'])[0]
                items = [entry['payload'] for entry in agent_sessions.recent_lines(Path(row['rollout_path']))
                         if entry.get('type') == 'response_item']
                requests = [part.get('text', '') for item in items if item.get('role') == 'user'
                            for part in item.get('content', ()) if part.get('type') == 'input_text']
                if normalize(preview['packet']) in map(normalize, requests):
                    check(len(cards) == 1 and Path(card['directory']).samefile(project), 'Unexpected Codex session or folder.')
                    return card['id'], version
            time.sleep(.5)
        raise RuntimeError('Codex did not complete the interactive fixture: ' + diagnostics(output))


def run(exe, interactive=False, managed=False, codex=False, long_request=False):
    codex_root = TemporaryDirectory(prefix='.megaworking-codex-check-', dir=Path.home()) if codex else nullcontext()
    with codex_root as codex_dir, TemporaryDirectory(prefix='mw opencode v2 ') as name:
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
        codex_env = {}
        if codex:
            env = {key: value for key, value in env.items()
                   if not key.upper().startswith(('CODEX_', 'OPENAI_', 'CHATGPT_', 'OLLAMA_'))}
            home = Path(codex_dir) / 'codex'
            configure_codex(home, project)
            codex_env = {'CODEX_HOME': str(home), 'TERM': 'xterm-256color'}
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
            with patch.dict(os.environ, {**env, **options, **codex_env,
                                         'MEGAWORKING_HOME': str(root / 'megaworking')}, clear=True):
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
                task = 'Inspect duplicate ID A17 next.'
                if long_request:
                    task += ' Background only.' * 90
                session(exe, project, fixture_env, url, task + ' Do not edit files.', *source_opts, '--session', source)
                session(exe, project, fixture_env, url, 'Continue', *source_opts, '--session', source)
                cards = workbench.mutate('sessions', {'agent': 'opencode'})['sessions']
                check(len(cards) == 1 and cards[0]['id'] == source, 'Synthetic source is not the only listed session.')
                preview = workbench.mutate('session-preview', data)
                packet = preview['packet']
                check(preview['directory'] == str(project) and cards[0]['directory'] == str(project), 'Original folder was lost.')
                check(preview['followUp'] and 'A17' in preview['earlierRequest'], 'The prior task was not recovered.')
                if long_request:
                    check('[middle omitted]' in preview['earlierRequest'] and
                          preview['earlierRequest'].endswith('Do not edit files.'), 'The last constraint was dropped.')
                check('Run tests' not in packet and password not in packet and preview['bytes'] <= h.PROMPT_LIMIT,
                      'History, password or excessive text in handoff.')
                check(not (project / '.agents').exists(), 'Preview wrote a Skill before confirmation.')
                if codex:
                    target, codex_version = codex_handoff(source, project, preview)
                    target_info = {'codex': codex_version, 'packetReceived': True}
                elif interactive:
                    target, answer, tokens = interactive_handoff(source, project, preview)
                else:
                    target, answer, tokens = session(exe, project, fixture_env, url, packet, '--agent', 'handoff-target',
                                                     '--title', 'Synthetic V2 recipient')
                if not codex:
                    answer = re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', answer.strip())
                    check(json.loads(answer) == {'id': 'A17', 'allow_edits': False}, f'Expected 2 task facts, got {answer!r}.')
                    target_info = {'facts': '2/2', 'lastStepTokens': tokens}
                cards = workbench.mutate('sessions', {'agent': 'opencode'})['sessions']
                check(any(c['id'] == source for c in cards), 'Source OpenCode session was removed.')
                if codex:
                    cards = workbench.mutate('sessions', {'agent': 'codex'})['sessions']
                check(target != source and any(c['id'] == target and Path(c['directory']).samefile(project) for c in cards),
                      'Target did not start a fresh session in the original directory.')
                check(not any(project.iterdir()), 'A file was written in the sample project.')
                print(json.dumps({'openCode': version, 'model': MODEL, 'newSession': True, 'sameFolder': True,
                                  'managed': managed, 'interactive': interactive or codex,
                                  **({'longRequestTailRetained': True} if long_request else {}),
                                  'packetBytes': preview['bytes'], **target_info}))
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--interactive', action='store_true', help='Verify the Windows TUI using optional pywinpty.')
    mode.add_argument('--codex', action='store_true', help='Verify prompt delivery to the installed Codex Windows TUI.')
    parser.add_argument('--managed', action='store_true', help='Verify automatic discovery of an isolated managed service.')
    parser.add_argument('--long-request', action='store_true', help='Check a constraint at the end of a long request.')
    args = parser.parse_args()
    if (args.interactive or args.codex) and os.name != 'nt':
        parser.error('--interactive and --codex require Windows and pywinpty')
    run(args.opencode.resolve(strict=True), args.interactive, args.managed, args.codex, args.long_request)
