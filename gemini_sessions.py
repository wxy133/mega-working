"""Read only project-bound main session JSONL files from Gemini CLI."""

import hashlib
import json
import os
from pathlib import Path
import re


SESSION_ID = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
SESSION_FILE = re.compile(r'session-\d{4}-\d{2}-\d{2}T\d{2}-\d{2}(?:-\d+)?-([0-9a-f]{8})\.jsonl')
HEAD_LIMIT = 64 * 1024
PATH_LIMIT = 32 * 1024


def candidates(session_id=None):
    home = Path(os.environ.get('GEMINI_CLI_HOME') or Path.home()).expanduser()
    if not home.is_absolute():
        return
    try:
        tmp = (home / '.gemini' / 'tmp').resolve(strict=True)
        for slug in tmp.iterdir():
            try:
                if slug.resolve(strict=True) != slug or not slug.is_dir():
                    continue
                chats = slug / 'chats'
                marker = slug / '.project_root'
                if (chats.resolve(strict=True) != chats or not chats.is_dir()
                        or marker.resolve(strict=True) != marker or not marker.is_file()):
                    continue
                with marker.open('rb') as stream:
                    raw = stream.read(PATH_LIMIT + 1)
                if len(raw) > PATH_LIMIT:
                    continue
                owner = raw.decode('utf-8').strip()
                if not owner or '\0' in owner or owner.replace('\\', '/').startswith('//'):
                    continue
                directory = Path(owner)
                if not directory.is_absolute() or not (directory := directory.resolve(strict=True)).is_dir():
                    continue
                for path in chats.glob(f'session-*-{session_id[:8] if session_id else "*"}.jsonl'):
                    try:
                        if SESSION_FILE.fullmatch(path.name) and path.resolve(strict=True) == path and path.is_file():
                            yield path.stat().st_mtime_ns // 1_000_000, path, directory
                    except (OSError, RuntimeError):
                        continue
            except (OSError, RuntimeError, ValueError):
                continue
    except (OSError, RuntimeError):
        return


def header(path, directory):
    if not (filename := SESSION_FILE.fullmatch(path.name)):
        return None
    try:
        with path.open('rb') as stream:
            raw = stream.read(HEAD_LIMIT)
        first, rest = raw.split(b'\n', 1)
        meta = json.loads(first)
        if not isinstance(meta, dict) or meta.get('kind', 'main') != 'main':
            return None
        session_id = meta.get('sessionId')
        expected = hashlib.sha256(str(directory).encode('utf-8')).hexdigest()
        if (isinstance(session_id, str) and SESSION_ID.fullmatch(session_id)
                and session_id[:8] == filename[1] and meta.get('projectHash') == expected):
            return session_id, rest.split(b'\n')
    except (OSError, ValueError, RecursionError):
        return None


def messages(records):
    seen = set()
    deleted = set()
    patches = {}
    for record in records:
        settings = record.get('$set')
        if '$rewindTo' in record or isinstance(settings, dict) and 'messages' in settings:
            break
        patch = record.get('$patch')
        if isinstance(patch, dict):
            if patch.get('orderIds'):
                break
            if isinstance(ids := patch.get('removeIds'), list):
                deleted.update(mid for mid in ids if isinstance(mid, str))
            updates = patch.get('updates')
            for update in [patch, *(updates if isinstance(updates, list) else [])]:
                if isinstance(update, dict) and isinstance(mid := update.get('id'), str) and 'content' in update:
                    patches.setdefault(mid, update['content'])
            continue
        mid, kind = record.get('id'), record.get('type')
        if not isinstance(mid, str) or not mid or mid in seen or mid in deleted or kind not in ('user', 'gemini'):
            continue
        seen.add(mid)
        content = patches.get(mid, record.get('content'))
        if isinstance(content, str):
            plain, text = True, content
        elif isinstance(content, list):
            if not content:
                continue
            plain = (len(content) == 1 and isinstance(content[0], dict)
                     and set(content[0]) == {'text'} and isinstance(content[0]['text'], str))
            if plain and kind == 'user':
                text = content[0]['text']
            else:
                text = ' '.join(part['text'][:5000] for part in content[:10]
                                if isinstance(part, dict) and isinstance(part.get('text'), str))
        else:
            continue
        if text.strip() and not text.lstrip().startswith(('<session_context>', '<system-reminder>', '<tool_result>')):
            yield mid, 'assistant' if kind == 'gemini' else 'user', text, plain
