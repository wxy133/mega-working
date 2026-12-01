"""Build the Windows x64 portable ZIP from tracked app files and pinned CPython."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
PYTHON = '3.13.17'
RUNTIME_URL = f'https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip'
# Published in the Windows embeddable package row on python.org.
RUNTIME_SHA256 = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'
FILES = (
    'LICENSE', 'THIRD_PARTY_NOTICES.md', 'megaworking.cmd',
    'agent_sessions.py', 'agent_tools.py', 'captures.py', 'gemini_sessions.py', 'handoff.py', 'opencode_v2.py',
    'routines.py', 'workbench.py',
    'assets/handoff-icon.svg',
    'web/LICENSE-lucide.txt', 'web/agent-codex.png', 'web/agent-trae.png', 'web/app.css', 'web/app.js',
    'web/galaxy.css', 'web/galaxy.js', 'web/icons.svg', 'web/index.html',
)


def build(output):
    with urlopen(RUNTIME_URL, timeout=60) as response:
        runtime = response.read()
    if hashlib.sha256(runtime).hexdigest() != RUNTIME_SHA256:
        raise ValueError('CPython archive SHA-256 does not match the pinned release.')

    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(BytesIO(runtime)) as source, ZipFile(output, 'w') as bundle:
        def add(path, content):
            info = ZipInfo(f'megaworking/{path}')
            bundle.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)

        for path in FILES:
            add(path, (ROOT / path).read_bytes())
        add('START-HERE.txt', (ROOT / 'scripts' / 'portable-readme.txt').read_bytes())
        for path in sorted(source.namelist()):
            if path.endswith('/'):
                continue
            contents = source.read(path)
            if path.endswith('._pth'):
                # Keep CPython isolated from system packages while allowing app imports.
                contents = contents.rstrip() + b'\r\n..\r\n'
            add(f'runtime/{path}', contents)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.output)
    print(f'{hashlib.sha256(args.output.read_bytes()).hexdigest()}  {args.output.name}')
