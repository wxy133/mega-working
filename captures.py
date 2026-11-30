"""One explicit handoff card per directory, never a conversation archive."""

from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time

import handoff as h


LIMIT = 20


def identity(directory):
    return hashlib.sha256(os.path.normcase(str(directory)).encode('utf-8')).hexdigest()


def store_path():
    return h.state_directory() / 'trae-cards.sqlite3'


def connect(path, read_only=False):
    if read_only:
        db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1.5)
    else:
        db = sqlite3.connect(path, timeout=2)
        db.execute('PRAGMA secure_delete = ON')
    db.row_factory = sqlite3.Row
    return db


def replace(directory, task):
    path = store_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = identity(directory)
    with closing(connect(path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY, directory TEXT NOT NULL, '
                   'title TEXT NOT NULL, updated INTEGER NOT NULL, task TEXT NOT NULL)')
        db.execute('INSERT INTO cards VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET '
                   'directory=excluded.directory, title=excluded.title, updated=excluded.updated, task=excluded.task',
                   (key, str(directory), task['goal'], time.time_ns() // 1_000_000, h.compact(task)))
        db.execute('DELETE FROM cards WHERE id <> ? AND id NOT IN '
                   '(SELECT id FROM cards WHERE id <> ? ORDER BY updated DESC, id DESC LIMIT ?)', (key, key, LIMIT - 1))


def clear(directory):
    path = store_path()
    if not path.is_file():
        return False
    try:
        with closing(connect(path)) as db, db:
            return bool(db.execute('DELETE FROM cards WHERE id = ?', (identity(directory),)).rowcount)
    except sqlite3.Error:
        raise h.HandoffError('Cannot clear the local Trae checkpoint. Try again shortly.') from None


def rows():
    path = store_path()
    if not path.is_file():
        return []
    with closing(connect(path, read_only=True)) as db:
        return db.execute('SELECT id, directory, title, updated FROM cards ORDER BY updated DESC, id DESC LIMIT ?',
                          (LIMIT,)).fetchall()


def selected(session_id):
    path = store_path()
    if not path.is_file():
        return None
    with closing(connect(path, read_only=True)) as db:
        row = db.execute('SELECT * FROM cards WHERE id = ?', (session_id,)).fetchone()
        return (row, json.loads(row['task'])) if row else None


def read_clipboard():
    if os.name != 'nt':
        raise h.HandoffError('Clipboard capture is Windows-only. Use --file or UTF-8 stdin on this platform.')
    powershell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = ("$ErrorActionPreference='Stop'; $text=Get-Clipboard -Raw; if ($text -isnot [string]) { exit 2 }; "
              f"if ([Text.Encoding]::UTF8.GetByteCount($text) -gt {h.INPUT_LIMIT}) {{ exit 3 }}; "
              "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); [Console]::Write($text)")
    try:
        result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', script],
                                capture_output=True, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        raise h.HandoffError('Cannot read the clipboard. Use --file or UTF-8 stdin.') from None
    if result.returncode == 3:
        raise h.HandoffError(f'Clipboard exceeds {h.INPUT_LIMIT} UTF-8 bytes. Copy a short JSON checkpoint.')
    if result.returncode or not result.stdout.strip():
        raise h.HandoffError('Clipboard does not contain text. Copy the checkpoint JSON first.')
    raw = result.stdout.strip()
    if raw.startswith(b'```') and raw.endswith(b'```'):
        opening, divider, body = raw.partition(b'\n')
        if divider and opening.strip().lower() in (b'```', b'```json'):
            raw = body[:-3]
    return h.read_json(io.BytesIO(raw), 'Clipboard checkpoint')
