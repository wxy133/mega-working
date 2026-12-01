"""Allowlisted Agent catalog and interactive Windows launchers for the star map."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess

import handoff as h


@dataclass(frozen=True)
class Tool:
    name: str
    docs: str = ''
    kind: str = 'cli'
    command: str = ''
    flags: tuple[str, ...] = ()
    npm_entries: tuple[str, ...] = ()
    extra_dirs: tuple[tuple[str, str], ...] = ()
    paste: bool = False
    note: str = ''


TOOLS = {
    'codex': Tool('Codex', 'https://developers.openai.com/codex/cli', command='codex',
                  npm_entries=('@openai/codex/bin/codex.js',)),
    'opencode': Tool('OpenCode', 'https://opencode.ai/docs/cli/', command='opencode', flags=('--prompt',),
                     npm_entries=('opencode-ai/bin/opencode',)),
    'trae': Tool('Trae', 'https://www.trae.ai/', kind='desktop'),
    'claude': Tool('Claude Code', 'https://code.claude.com/docs/en/setup', command='claude',
                   npm_entries=('@anthropic-ai/claude-code/bin/claude.exe', '@anthropic-ai/claude-code/cli.js'),
                   extra_dirs=(('USERPROFILE', '.local/bin'),)),
    'grok': Tool('Grok Build', 'https://docs.x.ai/build', command='grok', paste=True,
                 extra_dirs=(('GROK_BIN_DIR', ''), ('USERPROFILE', '.grok/bin'))),
    'gemini': Tool('Gemini CLI', 'https://geminicli.com/docs/', command='gemini', flags=('--prompt-interactive',),
                   npm_entries=('@google/gemini-cli/bundle/gemini.js', '@google/gemini-cli/dist/index.js'),
                   note='免费及 Google One 用户使用 Antigravity CLI'),
    'antigravity': Tool('Antigravity CLI', 'https://antigravity.google/docs/getting-started?tab=cli',
                        command='agy', flags=('-i',),
                        extra_dirs=(('LOCALAPPDATA', 'agy/bin'), ('USERPROFILE', '.local/bin'))),
    'cursor': Tool('Cursor CLI', 'https://cursor.com/docs/cli/installation', command='cursor-agent',
                   extra_dirs=(('LOCALAPPDATA', 'cursor-agent'),)),
    'copilot': Tool('GitHub Copilot CLI',
                    'https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli',
                    command='copilot', flags=('-i',), npm_entries=('@github/copilot/npm-loader.js',)),
    'claude-web': Tool('Claude 网页版', 'https://claude.ai/new', kind='web'),
    'grok-web': Tool('Grok 网页版', 'https://grok.com/', kind='web'),
    'gemini-web': Tool('Gemini 网页版', 'https://gemini.google.com/app', kind='web'),
    'chatgpt-web': Tool('ChatGPT 网页版', 'https://chatgpt.com/', kind='web'),
    'other': Tool('其他工具', kind='manual'),
}


def _windows():
    return os.name == 'nt'


def _candidate_dirs(tool):
    # Do not implicitly search the session or server working directory.
    yield from (Path(part.strip('"')) for part in os.get_exec_path())
    for name, suffix in (*tool.extra_dirs, ('APPDATA', 'npm'), ('LOCALAPPDATA', 'Microsoft/WinGet/Links')):
        if value := os.environ.get(name):
            yield Path(value) / suffix


def _codex_package_roots():
    if os.name != 'nt':
        return
    import ctypes as c
    from ctypes import wintypes as w

    try:
        packages = c.windll.kernel32.GetPackagesByPackageFamily
        location = c.windll.kernel32.GetPackagePathByFullName
    except (AttributeError, OSError):
        return
    uint_ptr = c.POINTER(c.c_uint32)
    packages.argtypes = (w.LPCWSTR, uint_ptr, c.POINTER(w.LPWSTR), uint_ptr, w.LPWSTR)
    packages.restype = w.LONG
    location.argtypes = (w.LPCWSTR, uint_ptr, w.LPWSTR)
    location.restype = w.LONG

    family = 'OpenAI.Codex_2p2nqsd0c76g0'
    count, length = c.c_uint32(), c.c_uint32()
    insufficient_buffer = 122
    # AppModel returns the buffer sizes on the first call and fills them on the second.
    if packages(family, c.byref(count), None, c.byref(length), None) != insufficient_buffer:
        return
    if not (0 < count.value <= 32 and 0 < length.value <= 16384):
        return
    names, buffer = (w.LPWSTR * count.value)(), c.create_unicode_buffer(length.value)
    if packages(family, c.byref(count), names, c.byref(length), buffer) != 0:
        return
    for name in names:
        size = c.c_uint32()
        if not name or location(name, c.byref(size), None) != insufficient_buffer or not 0 < size.value <= 32768:
            continue
        path = c.create_unicode_buffer(size.value)
        if location(name, c.byref(size), path) == 0:
            yield Path(path.value)


def _codex_bundled_exes():
    return {root / 'app' / 'resources' / 'codex.exe' for root in _codex_package_roots()
            if root.is_absolute() and not root.as_posix().startswith('//')}


def _codex_standalone_flags(command):
    if len(command) != 1 or Path(command[0]) not in _codex_bundled_exes():
        return []
    # Some desktop bundles have a CLI but not the package it needs to start its daemon.
    try:
        result = subprocess.run([*command, '--help'], capture_output=True, timeout=3,
                                cwd=Path(command[0]).parent,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.TimeoutExpired):
        return []
    if result.returncode == 0 and re.search(rb'(?m)^[ \t]+--no-daemon(?:\s|$)', result.stdout):
        return ['--no-daemon']
    return []


def probe(target):
    """Return (detected, safe argv prefix), without running the CLI."""
    tool = TOOLS.get(target)
    if not tool or not tool.command:
        return False, None
    if not _windows():
        path = shutil.which(tool.command)
        return bool(path and Path(path).is_absolute()), None

    folders = [folder for folder in dict.fromkeys(_candidate_dirs(tool)) if folder.is_absolute()
               and not (target == 'copilot' and folder.name.casefold() == 'copilot-shim')]
    detected = False
    for folder in folders:
        exe = folder / (tool.command + '.exe')
        if exe.is_file():
            return True, [str(exe)]
        if not any((folder / (tool.command + suffix)).is_file() for suffix in ('.cmd', '.bat', '.ps1')):
            continue
        detected = True
        for entry in tool.npm_entries:
            path = folder / 'node_modules' / entry
            if not path.is_file():
                continue
            if path.suffix == '.exe':
                return True, [str(path)]
            node = next((base / 'node.exe' for base in (folder, *folders) if (base / 'node.exe').is_file()), None)
            if node:
                return True, [str(node), str(path)]
    if target == 'codex':
        candidates = _codex_bundled_exes()
        usable = [exe for exe in candidates if exe.is_file()]
        if len(usable) == 1:
            return True, [str(usable[0])]
        detected = detected or bool(candidates)
    return detected, None


def launcher_state(target, detected, command):
    if not supports_launch(target):
        return 'copy-only'
    if not detected:
        return 'not-found'
    if not _windows():
        return 'manual-platform'
    return 'ready' if command else 'unsupported-launcher'


def supports_launch(target):
    return isinstance(target, str) and target in TOOLS and bool(TOOLS[target].command)


def launch_args(target, packet):
    if not supports_launch(target):
        raise h.HandoffError('请选择支持自动启动的目标。', 'Choose a target that supports auto-launch.')
    detected, command = probe(target)
    state = launcher_state(target, detected, command)
    if state != 'ready':
        reasons = {'not-found': ('未找到目标 CLI，请重新检测或复制交接包。',
                                 'Target CLI not found. Rescan or copy the packet.'),
                   'manual-platform': ('此系统请复制交接包，在目标工具的新会话中提交。',
                                       'Auto-launch is unavailable on this system. Copy the packet into a fresh session.'),
                   'unsupported-launcher': ('启动入口暂不兼容，请手动打开目标工具并粘贴交接包。',
                                            'Unsupported launcher. Open the target manually and paste the packet.')}
        raise h.HandoffError(*reasons[state])
    tool = TOOLS[target]
    if target == 'codex':
        return [*command, *_codex_standalone_flags(command), packet]
    return command if tool.paste else [*command, *tool.flags, packet]


def catalog(sources):
    return {key: {'name': tool.name, 'kind': tool.kind, 'docs': tool.docs, 'paste': tool.paste,
                  'source': key in sources, 'native': bool(tool.command), 'note': tool.note}
            for key, tool in TOOLS.items()}
