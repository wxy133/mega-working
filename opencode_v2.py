"""Bounded read-only client for an explicitly configured local OpenCode 2 server."""

from base64 import b64encode
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import subprocess

import handoff as h


URL_ENV = 'MEGAWORKING_OPENCODE_V2_URL'
PASSWORD_ENV = 'MEGAWORKING_OPENCODE_V2_PASSWORD'
EXECUTABLE_ENV = 'MEGAWORKING_OPENCODE_V2_EXE'
LOOPBACK_URL = re.compile(r'http://(127\.0\.0\.1|\[::1\]):([1-9][0-9]{0,4})/?')
SESSION_ID = re.compile(r'ses_[0-9A-Za-z]{1,120}')
CLI_VERSION = re.compile(r'(?:opencode v)?2\.\d+\.\d+(?:[-+][\w.+-]+)?', re.I)
RESPONSE_LIMIT = 1024 * 1024
MESSAGE_LIMIT = 40
TIMEOUT = 2
_password = None


class ResponseTooLarge(h.HandoffError):
    def __init__(self):
        super().__init__('The OpenCode V2 response exceeds the read limit.')


def isolate_password():
    """Keep the secret out of ambient child environments."""
    global _password
    if PASSWORD_ENV in os.environ:
        _password = os.environ.pop(PASSWORD_ENV)


def configured():
    return bool(os.environ.get(URL_ENV))


def password():
    return os.environ.get(PASSWORD_ENV, _password)


def connect():
    match = LOOPBACK_URL.fullmatch(os.environ.get(URL_ENV, ''))
    if match is None or int(match[2]) > 65535:
        raise h.HandoffError(f'{URL_ENV} must be http://127.0.0.1:PORT or http://[::1]:PORT.')
    client = Client(match[1].strip('[]'), int(match[2]), password())
    info = client.get('/api/info')
    if not isinstance(info.get('version'), str) or not info['version'].startswith('2.'):
        raise h.HandoffError('The configured local service is not OpenCode V2.')
    return client


def launcher(probed):
    if explicit := os.environ.get(EXECUTABLE_ENV):
        path = Path(explicit)
        if (not path.is_absolute() or explicit.replace('\\', '/').startswith('//')
                or path.suffix.lower() != '.exe' or not path.is_file()):
            return None
        probed = [str(path)]
    if not probed:
        return None
    env = {key: value for key, value in os.environ.items() if key.upper() not in {PASSWORD_ENV, 'OPENCODE_PASSWORD'}}
    try:
        result = subprocess.run([*probed, '--version'], cwd=Path(__file__).resolve().parent, env=env,
                                capture_output=True, encoding='utf-8', errors='replace', timeout=3,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return probed if result.returncode == 0 and CLI_VERSION.fullmatch(result.stdout.strip()) else None


def launch_args(probed, packet):
    command = launcher(probed)
    if not command:
        raise h.HandoffError(f'未找到 OpenCode V2 CLI。请复制交接包，或设置 {EXECUTABLE_ENV} 后重新检测。')
    client = connect()
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {PASSWORD_ENV, 'OPENCODE_PASSWORD', 'NO_PROXY'}}
    no_proxy = os.environ.get('NO_PROXY', '')
    env['NO_PROXY'] = ','.join(filter(None, (no_proxy, '127.0.0.1', '::1', '[::1]')))
    if secret := password():
        env['OPENCODE_PASSWORD'] = secret
    return [*command, '--server', client.url, '--prompt', packet], env


class Client:
    def __init__(self, host, port, password):
        self.host, self.port = host, port
        self.url = f'http://[{host}]:{port}' if ':' in host else f'http://{host}:{port}'
        self.headers = {'Accept': 'application/json'}
        if password:
            key = b64encode(f'opencode:{password}'.encode()).decode('ascii')
            self.headers['Authorization'] = f'Basic {key}'

    def get(self, path):
        # This direct connection neither uses the environment proxy nor follows redirects.
        try:
            with closing(HTTPConnection(self.host, self.port, timeout=TIMEOUT)) as connection:
                connection.request('GET', path, headers=self.headers)
                with connection.getresponse() as response:
                    if response.status in (401, 403):
                        raise h.HandoffError(f'OpenCode V2 authentication failed. Check {PASSWORD_ENV}.')
                    if response.status == 404:
                        raise h.HandoffError('OpenCode V2 API or selected session was not found.')
                    if response.status != 200 or response.headers.get_content_type() != 'application/json':
                        raise h.HandoffError('OpenCode V2 did not return session JSON.')
                    if response.length is not None and response.length > RESPONSE_LIMIT:
                        raise ResponseTooLarge()
                    raw = response.read(RESPONSE_LIMIT + 1)
                    if len(raw) > RESPONSE_LIMIT:
                        raise ResponseTooLarge()
                    data = json.loads(raw)
        except (OSError, HTTPException):
            raise h.HandoffError('Cannot reach the configured local OpenCode V2 service. Is it running?') from None
        except (ValueError, RecursionError):
            raise h.HandoffError('OpenCode V2 returned invalid session JSON.') from None
        if not isinstance(data, dict):
            raise h.HandoffError('OpenCode V2 returned an unsupported response.')
        return data

    def records(self, path, kind):
        value = self.get(path).get('data')
        if not isinstance(value, kind):
            raise h.HandoffError('OpenCode V2 returned an unsupported session response.')
        return value

    def sessions(self, limit):
        return self.records(f'/api/session?limit={limit}&order=desc&parentID=null&archived=false', list)[:limit]

    def session(self, session_id):
        return self.records(f'/api/session/{session_id}', dict)

    def messages(self, session_id):
        route = f'/api/session/{session_id}/message?order=desc&limit='
        try:
            return self.records(route + str(MESSAGE_LIMIT), list)[:MESSAGE_LIMIT]
        except ResponseTooLarge:
            return self.records(route + '12', list)[:12]


def row(data):
    if not isinstance(data, dict):
        return None
    session_id, time, location = (data.get(key) for key in ('id', 'time', 'location'))
    if (not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id) or data.get('parentID') is not None
            or not isinstance(time, dict) or time.get('archived') is not None or not isinstance(location, dict)):
        return None
    updated, directory = time.get('updated'), location.get('directory')
    if (type(updated) is not int or not 0 < updated < 2**53 or not isinstance(directory, str)
            or directory.replace('\\', '/').startswith('//')):
        return None
    return {'id': session_id, 'updated': updated, 'directory': directory, 'title': data.get('title')}
