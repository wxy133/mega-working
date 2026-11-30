"""Exercise the packaged Windows app without system Python, Git, or agent CLIs."""

import json
import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
from zipfile import ZipFile


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def smoke(archive):
    with TemporaryDirectory(prefix='megaworking portable ') as tmp:
        temp = Path(tmp)
        with ZipFile(archive) as bundle:
            bundle.extractall(temp)
        folder = temp / 'megaworking'
        project = temp / 'Example project'
        project.mkdir()
        isolated = {**os.environ, 'PATH': str(Path(os.environ['SystemRoot']) / 'System32'),
                    'MEGAWORKING_HOME': str(temp / 'local data')}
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
            for asset in ('app.css', 'galaxy.css', 'app.js', 'galaxy.js', 'icons.svg', 'icon.svg',
                          'agent-codex.png', 'agent-trae.png'):
                check(bool(request(asset)), f'Missing packaged asset: {asset}')
            catalog = json.loads(request('api/boot'))['catalog']
            check({'codex', 'opencode', 'trae'} <= catalog.keys(), 'Missing agent catalog.')
            sessions = json.loads(request('api/sessions', {'agent': 'trae'}))['sessions']
            check(len(sessions) == 1, 'The packaged server must read the isolated checkpoint.')
            preview = json.loads(request('api/session-preview', {'agent': 'trae', 'id': sessions[0]['id']}))
            check(Path(preview['directory']).samefile(project), 'The original working folder must be preserved.')
            check('Inspect the fixture.' in preview['packet'] and preview['bytes'] <= 6000,
                  'The packaged server must return a bounded handoff.')
        finally:
            subprocess.run(['taskkill', '/pid', str(server.pid), '/t', '/f'], capture_output=True, timeout=15)
            server.wait(timeout=15)
            server.stdout.close()
    print('Portable Windows smoke passed: app, assets, loopback, and a non-Git SQLite checkpoint.')


if __name__ == '__main__':
    smoke(Path(sys.argv[1]))
