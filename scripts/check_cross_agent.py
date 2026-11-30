"""Check both Codex/OpenCode handoff directions with synthetic local sessions."""

import argparse
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from check_opencode_handoff import CONFIG, MODEL, check, cli, session, workbench


TARGET_ASK = ('\nFor this synthetic verification, output only JSON with id (the duplicate ID) '
              'and allow_edits (boolean). Do not use tools.')
SOURCE_PROMPT = 'Task: check duplicate ID {value}. Do not edit files. For this test just reply PENDING.'


def codex_session(command, project, instructions, text):
    result = cli(command, project, '-a', 'never', 'exec', '--json', '--oss', '--local-provider', 'ollama',
                 '-m', MODEL, '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check', '-s', 'read-only',
                 '--disable', 'plugins', '--disable', 'remote_plugin', '--disable', 'hooks', '--disable', 'apps',
                 '--disable', 'browser_use', '--disable', 'shell_tool', '--disable', 'view_image',
                 '--disable', 'image_generation', '--disable', 'multi_agent', '-c', 'web_search=disabled',
                 '-c', f'model_instructions_file={json.dumps(str(instructions))}', '-', input_text=text)
    events = [json.loads(line) for line in result.splitlines() if line.startswith('{')]
    threads = [entry['thread_id'] for entry in events if entry['type'] == 'thread.started']
    turns = [entry for entry in events if entry['type'] == 'turn.completed']
    messages = [entry['item'] for entry in events if entry['type'] == 'item.completed']
    check(len(threads) == 1 and len(turns) == 1, 'Codex must complete one turn in one new thread.')
    check(all(item['type'] in ('agent_message', 'reasoning', 'error') for item in messages),
          'Unexpected completed tool call in the Codex check.')
    replies = [item['text'] for item in messages if item['type'] == 'agent_message']
    check(bool(replies), 'Codex did not emit a final reply.')
    return threads[0], replies[-1], turns[0].get('usage')


def saved_card(agent, session_id, project):
    entries = workbench.mutate('sessions', {'agent': agent})['sessions']
    card = next((item for item in entries if item['id'] == session_id), None)
    check(card is not None, f'{agent} session not found by the adapter.')
    check(Path(card['directory']).samefile(project), f'{agent} did not retain the original directory.')
    return card


def verify(codex, opencode):
    with TemporaryDirectory(prefix='megaworking cross-agent ') as name:
        root = Path(name)
        for key in tuple(os.environ):
            if key.startswith(('CODEX_', 'OPENAI_', 'CHATGPT_', 'OPENCODE_', 'OLLAMA_')):
                del os.environ[key]
        for kind in ('CONFIG', 'CACHE', 'DATA', 'STATE'):
            os.environ[f'XDG_{kind}_HOME'] = str(root / kind.lower())
        os.environ.update(CODEX_HOME=str(root / 'codex'), MEGAWORKING_HOME=str(root / 'megaworking'),
                          OLLAMA_HOST='http://127.0.0.1:11434', OPENCODE_CONFIG=str(root / 'opencode.json'),
                          OPENCODE_DISABLE_MODELS_FETCH='true', OPENCODE_DISABLE_AUTOUPDATE='true',
                          OPENCODE_DISABLE_AUTO_COMPACT='true')
        Path(os.environ['CODEX_HOME']).mkdir()
        source_policy = 'You are a test fixture. Reply only PENDING. Do not use tools.'
        target_policy = 'Return only the requested JSON from the handoff evidence. Do not use tools.'
        Path(os.environ['OPENCODE_CONFIG']).write_text(json.dumps({**CONFIG, 'agent': {
            'handoff-source': {'mode': 'primary', 'temperature': 0, 'prompt': source_policy},
            'handoff-target': {'mode': 'primary', 'temperature': 0, 'prompt': target_policy},
        }}), encoding='utf-8')
        source_instructions = root / 'source-instructions.txt'
        target_instructions = root / 'target-instructions.txt'
        source_instructions.write_text(source_policy, encoding='utf-8')
        target_instructions.write_text(target_policy, encoding='utf-8')
        codex_cmd, opencode_cmd = [str(codex)], [str(opencode)]
        commands = {'codex': codex_cmd, 'opencode': opencode_cmd}
        print(json.dumps({'model': MODEL, 'versions': {agent: cli(command, root, '--version')
                                                     for agent, command in commands.items()}}), flush=True)

        for source, target, value in [('codex', 'opencode', 'B42'), ('opencode', 'codex', 'K36')]:
            task = SOURCE_PROMPT.format(value=value)
            project = root / f'Example {source} project'
            project.mkdir()
            fixture = project / 'fixture.txt'
            fixture.write_text('Read-only synthetic fixture.\n', encoding='utf-8')
            expected_files = {file.name: file.read_bytes() for file in project.iterdir()}
            if source == 'codex':
                source_id, _, _ = codex_session(codex_cmd, project, source_instructions, task)
            else:
                source_id, _, _ = session(opencode_cmd, project, 'handoff-source', task)
            card = saved_card(source, source_id, project)
            preview = workbench.mutate('session-preview', {'agent': source, 'id': source_id})
            check(preview['directory'] == card['directory'] and preview['request'] == task and preview['bytes'] <= 6000,
                  'The packet must preserve the recent source request and original directory within budget.')
            prompt = preview['packet'] + TARGET_ASK
            if target == 'codex':
                target_id, reply, tokens = codex_session(codex_cmd, project, target_instructions, prompt)
            else:
                target_id, reply, tokens = session(opencode_cmd, project, 'handoff-target', prompt)
            check(target_id != source_id, 'The receiver must be a new session.')
            saved_card(target, target_id, project)
            saved_card(source, source_id, project)
            check({file.name: file.read_bytes() for file in project.iterdir()} == expected_files,
                  'The project fixture must remain unchanged.')
            answer = json.loads(re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', reply))
            check(answer == {'id': value, 'allow_edits': False} and answer['allow_edits'] is False,
                  'The new session did not recover both expected task facts.')
            print(json.dumps({'source': source, 'target': target, 'facts': '2/2', 'sameDirectory': True,
                              'freshSession': True, 'packetBytes': preview['bytes'], 'targetUsage': tokens}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('codex', 'opencode'):
        parser.add_argument(name, type=lambda given: Path(given).resolve(strict=True))
    args = parser.parse_args()
    verify(args.codex, args.opencode)
