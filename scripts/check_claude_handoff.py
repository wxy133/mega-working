"""Check both Claude Code/OpenCode handoff directions with temporary local sessions."""

import argparse
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_cross_agent import SOURCE_PROMPT, TARGET_ASK, saved_card
from check_opencode_handoff import CONFIG, MODEL, check, cli, session, workbench


def claude_session(exe, project, prompt, instructions, mcp_config):
    result = json.loads(cli([str(exe)], project, '--print', '--output-format', 'json', '--model', MODEL,
                            '--system-prompt', instructions, '--tools', '', '--setting-sources', '',
                            '--strict-mcp-config', '--mcp-config', str(mcp_config), '--disable-slash-commands',
                            input_text=prompt))
    check(result.get('type') == 'result' and not result.get('is_error'), 'Claude Code did not complete the request.')
    check(result.get('num_turns') == 1, 'Expected one Claude Code turn, without tool calls.')
    return result['session_id'], result['result'].strip(), result.get('usage')


def verify(claude, opencode):
    with TemporaryDirectory(prefix='megaworking claude ') as name:
        root = Path(name).resolve()
        home = root / 'claude home'
        home.mkdir()
        config = root / 'opencode.json'
        mcp_config = root / 'empty-mcp.json'
        mcp_config.write_text('{"mcpServers":{}}', encoding='utf-8')
        source_policy = 'You are a test fixture. Always reply only PENDING. Do not use tools.'
        target_policy = 'Return only the requested JSON from the handoff evidence. Do not use tools.'
        config.write_text(json.dumps({**CONFIG, 'agent': {
            'handoff-source': {'mode': 'primary', 'temperature': 0, 'prompt': source_policy},
            'handoff-target': {'mode': 'primary', 'temperature': 0, 'prompt': target_policy},
        }}), encoding='utf-8')
        retained_bash = os.environ.get('CLAUDE_CODE_GIT_BASH_PATH')
        excluded = ('ANTHROPIC_', 'CLAUDE_', 'OPENAI_', 'OPENCODE_', 'MEGAWORKING_', 'XDG_')
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith(excluded)}
        env.update({f'XDG_{kind}_HOME': str(root / kind.lower()) for kind in ('CONFIG', 'CACHE', 'DATA', 'STATE')})
        env.update(CLAUDE_CONFIG_DIR=str(home), ANTHROPIC_BASE_URL='http://127.0.0.1:11434',
                   ANTHROPIC_AUTH_TOKEN='local-ollama', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
                   DISABLE_AUTOUPDATER='1', OPENCODE_CONFIG=str(config), OPENCODE_DISABLE_MODELS_FETCH='true',
                   OPENCODE_DISABLE_AUTOUPDATE='true', OPENCODE_DISABLE_AUTO_COMPACT='true',
                   MEGAWORKING_HOME=str(root / 'megaworking'))
        if retained_bash:
            env['CLAUDE_CODE_GIT_BASH_PATH'] = retained_bash
        commands = {'claude': [str(claude)], 'opencode': [str(opencode)]}
        with patch.dict(os.environ, env, clear=True):
            versions = {agent: cli(command, root, '--version') for agent, command in commands.items()}
            check(versions['opencode'].startswith('1.'), 'Pass an OpenCode V1 CLI for this check.')
            print(json.dumps({'model': MODEL, 'versions': versions}), flush=True)
            for source, target, value in [('claude', 'opencode', 'C57'), ('opencode', 'claude', 'O28')]:
                project = root / f'Example {source} project'
                project.mkdir()
                fixture = project / 'fixture.txt'
                original = b'Read-only synthetic fixture.\n'
                fixture.write_bytes(original)
                task = SOURCE_PROMPT.format(value=value)
                if source == 'claude':
                    source_id, _, _ = claude_session(claude, project, task, source_policy, mcp_config)
                else:
                    source_id, _, _ = session([str(opencode)], project, 'handoff-source', task)
                card = saved_card(source, source_id, project)
                preview = workbench.mutate('session-preview', {'agent': source, 'id': source_id})
                check(preview['directory'] == card['directory'] and preview['request'] == task and preview['bytes'] <= 6000,
                      'Unexpected original directory or task packet.')
                text = preview['packet'] + TARGET_ASK
                if target == 'claude':
                    target_id, answer, usage = claude_session(claude, project, text, target_policy, mcp_config)
                else:
                    target_id, answer, usage = session([str(opencode)], project, 'handoff-target', text)
                check(target_id != source_id, 'The target must start a fresh session.')
                saved_card(target, target_id, project)
                saved_card(source, source_id, project)
                check({file.name: file.read_bytes() for file in project.iterdir()} == {fixture.name: original},
                      'The temporary project was changed.')
                answer = json.loads(re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', answer))
                check(answer == {'id': value, 'allow_edits': False} and answer['allow_edits'] is False,
                      'The receiver did not recover both expected facts.')
                print(json.dumps({'source': source, 'target': target, 'sameDirectory': True, 'freshSession': True,
                                  'facts': '2/2', 'packetBytes': preview['bytes'], 'targetUsage': usage}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('claude', type=lambda path: Path(path).resolve(strict=True))
    parser.add_argument('opencode', type=lambda path: Path(path).resolve(strict=True))
    args = parser.parse_args()
    verify(args.claude, args.opencode)
