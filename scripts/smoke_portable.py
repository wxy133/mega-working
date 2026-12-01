"""Exercise the packaged Windows app without system Python, Git, or agent CLIs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from queue import Queue
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
from zipfile import ZipFile


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def smoke(archive, *, expect_registered_codex=False):
    with TemporaryDirectory(prefix='megaworking portable ') as tmp:
        temp = Path(tmp)
        with ZipFile(archive) as bundle:
            bundle.extractall(temp)
        folder = temp / 'megaworking'
        project = temp / 'Example project'
        project.mkdir()
        project = project.resolve()
        gemini_home = temp / 'Gemini home'
        gemini_project = gemini_home / '.gemini' / 'tmp' / 'example-project'
        chats = gemini_project / 'chats'
        chats.mkdir(parents=True)
        (gemini_project / '.project_root').write_text(os.path.normcase(str(project)), encoding='utf-8')
        session_id = 'eee0d814-b686-4d7a-a674-bdbeec0bf39b'
        session_file = chats / 'session-2026-11-30T06-48-eee0d814.jsonl'
        session_file.write_text('\n'.join(map(json.dumps, (
            {'sessionId': session_id, 'kind': 'main', 'projectHash': hashlib.sha256(str(project).encode()).hexdigest()},
            {'id': 'synthetic-message', 'type': 'user', 'content': [{'text': 'Inspect the Gemini fixture.'}]},
        ))) + '\n', encoding='utf-8')
        isolated = {**os.environ, 'PATH': str(Path(os.environ['SystemRoot']) / 'System32'),
                    'MEGAWORKING_HOME': str(temp / 'local data'), 'GEMINI_CLI_HOME': str(gemini_home),
                    'XDG_STATE_HOME': str(temp / 'state'), 'MEGAWORKING_OPENCODE_V2_URL': ''}
        launcher = [os.environ['ComSpec'], '/d', '/c', 'call', str(folder / 'megaworking.cmd')]
        result = subprocess.run([*launcher, '--version'], cwd=project, env=isolated,
                                check=True, capture_output=True, timeout=15)
        check(result.stdout.strip().count(b'.') == 2, 'The bundled CLI must report a version.')
        draft = project / 'sample.json'
        draft.write_text(json.dumps({'goal': 'Check the portable startup', 'next': 'Inspect the fixture.'}), encoding='utf-8')
        subprocess.run([*launcher, 'capture', 'trae', '--file', str(draft)], cwd=project,
                       env=isolated, check=True, timeout=15)

        server = subprocess.Popen([*launcher, 'ui', '--port', '0', '--no-browser'], cwd=project,
                                  env=isolated, stdout=subprocess.PIPE)
        try:
            lines = Queue()
            Thread(target=lambda: lines.put(server.stdout.readline()), daemon=True).start()
            url = lines.get(timeout=15).decode('ascii').strip()
            check(url.startswith('http://127.0.0.1:'), 'The packaged UI must bind to loopback.')

            def request(path, body=None):
                data = json.dumps(body).encode('utf-8') if body is not None else None
                headers = {'Origin': url.rstrip('/'), 'Content-Type': 'application/json'}
                with urlopen(Request(url + path, data=data, headers=headers), timeout=15) as response:
                    return response.read()

            check(b'id="galaxy-map"' in request(''), 'Missing map HTML.')
            for lang in ('en', 'zh'):
                check(b'id="galaxy-map"' in request(f'?lang={lang}'), f'Missing {lang} map HTML.')
            for asset in ('app.css', 'galaxy.css', 'app.js', 'galaxy.js', 'icons.svg', 'icon.svg',
                          'agent-codex.png', 'agent-trae.png'):
                check(bool(request(asset)), f'Missing packaged asset: {asset}')
            boot = json.loads(request('api/boot'))
            check({'codex', 'opencode', 'trae', 'gemini'} <= boot['catalog'].keys(), 'Missing agent catalog.')
            if expect_registered_codex:
                check(boot['launcherStates']['codex'] == 'ready' and boot['agents']['codex'],
                      'The packaged app must find the registered Codex launcher outside PATH.')
            sessions = json.loads(request('api/sessions', {'agent': 'trae'}))['sessions']
            check(len(sessions) == 1, 'The packaged server must read the isolated checkpoint.')
            preview = json.loads(request('api/session-preview', {'agent': 'trae', 'id': sessions[0]['id']}))
            check(Path(preview['directory']).samefile(project), 'The original working folder must be preserved.')
            check('Inspect the fixture.' in preview['packet'] and preview['bytes'] <= 6000,
                  'The packaged server must return a bounded handoff.')
            sessions = json.loads(request('api/sessions', {'agent': 'gemini'}))['sessions']
            check([card['id'] for card in sessions] == [session_id], 'Missing Gemini JSONL session in the portable app.')
            preview = json.loads(request('api/session-preview', {'agent': 'gemini', 'id': session_id}))
            check(Path(preview['directory']).samefile(project) and 'Inspect the Gemini fixture.' in preview['packet'],
                  'The packaged Gemini adapter must keep the original directory and request.')
        finally:
            subprocess.run(['taskkill', '/pid', str(server.pid), '/t', '/f'], capture_output=True, timeout=15)
            server.wait(timeout=15)
            server.stdout.close()
    print('Portable Windows smoke passed: app, assets, loopback, Trae checkpoint and Gemini JSONL handoff.')
    if expect_registered_codex:
        print('Registered Codex: detected and ready with no Codex CLI on PATH.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--expect-registered-codex', action='store_true',
                        help='Requires a registered Codex desktop package with its bundled CLI.')
    args = parser.parse_args()
    smoke(args.archive, expect_registered_codex=args.expect_registered_codex)
