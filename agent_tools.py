"""Allowlisted Agent catalog and interactive Windows launchers for the star map."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil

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
    'codex': Tool('Codex', 'https://developers.openai.com/codex/cli', command='codex'),
    'opencode': Tool('OpenCode', 'https://opencode.ai/docs/cli/', command='opencode', flags=('--prompt',)),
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


def probe(target):
    """Return (detected, safe argv prefix), without running the CLI."""
    tool = TOOLS.get(target)
    if not tool or not tool.command:
        return False, None
    if target in h.TARGETS:
        try:
            return True, h.target_command(target)
        except h.HandoffError:
            return False, None
    if not _windows():
        path = shutil.which(tool.command)
        return bool(path), None

    detected = False
    for folder in dict.fromkeys(_candidate_dirs(tool)):
        if not folder.is_absolute() or (target == 'copilot' and folder.name.casefold() == 'copilot-shim'):
            continue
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
            adjacent = folder / 'node.exe'
            node = str(adjacent) if adjacent.is_file() else shutil.which('node.exe')
            if node and Path(node).is_absolute():
                return True, [node, str(path)]
    return detected, None


def supports_launch(target):
    return isinstance(target, str) and target in TOOLS and bool(TOOLS[target].command)


def launch_args(target, packet):
    if not supports_launch(target):
        raise h.HandoffError('请选择支持自动启动的目标。')
    _, command = probe(target)
    if not command:
        raise h.HandoffError('找不到可用的启动程序。请重新检测，或复制交接包。')
    tool = TOOLS[target]
    return command if tool.paste else [*command, *tool.flags, packet]


def catalog(sources):
    return {key: {'name': tool.name, 'kind': tool.kind, 'docs': tool.docs, 'paste': tool.paste,
                  'source': key in sources, 'native': bool(tool.command), 'note': tool.note}
            for key, tool in TOOLS.items()}
