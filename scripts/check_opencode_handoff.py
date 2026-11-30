"""Check a real OpenCode round trip in temporary directories, with a local model."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import agent_tools
from benchmarks.run import CONFIG, MODEL
import workbench


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def cli(command, cwd, *args, input_text=None):
    result = subprocess.run([*command, *args], cwd=cwd, capture_output=True,
                            input=input_text, encoding='utf-8', errors='replace', timeout=120)
    if result.returncode:
        raise RuntimeError((result.stderr.strip() or result.stdout.strip())[-1200:])
    return result.stdout.strip()


def session(command, project, agent, prompt, *options):
    # The run subcommand can add quotes to positional arguments with spaces. Use stdin verbatim.
    output = cli(command, project, 'run', '--pure', '--format', 'json', '--dir', str(project),
                 '--agent', agent, '--model', f'local-handoff/{MODEL}', *options, input_text=prompt)
    events = [json.loads(line) for line in output.splitlines() if line.startswith('{')]
    check(not any(evt['type'] == 'error' for evt in events), 'OpenCode reported a model error.')
    finished = [event for event in events if event['type'] == 'step_finish']
    check(bool(finished), 'OpenCode did not complete a model step.')
    reply = ''.join(event['part']['text'] for event in events if event['type'] == 'text').strip()
    return finished[-1]['sessionID'], reply, finished[-1]['part'].get('tokens')


def run(exe):
    with TemporaryDirectory(prefix='megaworking opencode ') as name:
        temp = Path(name)
        config = temp / 'opencode.json'
        config.write_text(json.dumps({**CONFIG, 'agent': {
            'handoff-source': {'mode': 'primary', 'temperature': 0,
                               'prompt': 'Reply Not executed. Never use tools or run a test.'},
            'handoff-target': {'mode': 'primary', 'temperature': 0,
                               'prompt': 'Read the JSON handoff notes. Return only a JSON object '
                                         'with request equal to the exact recent_user_request value. No tools.'},
        }}), encoding='utf-8')
        for key in tuple(os.environ):
            if key.startswith('OPENCODE_'):
                del os.environ[key]
        for kind in ('CONFIG', 'CACHE', 'DATA', 'STATE'):
            os.environ[f'XDG_{kind}_HOME'] = str(temp / kind.lower())
        os.environ.update(PATH=str(exe.parent) + os.pathsep + os.environ['PATH'], OPENCODE_CONFIG=str(config),
                          OPENCODE_DISABLE_MODELS_FETCH='true', OPENCODE_DISABLE_AUTOUPDATE='true',
                          OPENCODE_DISABLE_AUTO_COMPACT='true', MEGAWORKING_HOME=str(temp / 'megaworking'))
        project = temp / 'Example project'
        project.mkdir()
        command = [str(exe)]
        version = cli(command, project, '--version')
        prompt = 'Run tests'
        source, _, _ = session(command, project, 'handoff-source', prompt)
        for matches in (2, 3):
            resumed, _, _ = session(command, project, 'handoff-source', prompt, '--session', source)
            check(resumed == source, 'The source messages must be in one session.')
            preview = workbench.mutate('session-preview', {'agent': 'opencode', 'id': source})
            check(preview['skills']['best'] == matches, 'Expected distinct prompt turns.')
            check(len(preview['skills']['items']) == (matches == 3), 'Wrong Skill draft threshold.')
        entries = workbench.mutate('sessions', {'agent': 'opencode'})['sessions']
        card = next(entry for entry in entries if entry['id'] == source)
        check(Path(card['directory']).samefile(project), 'The source session must use the original folder.')
        packet = preview['packet']
        check(preview['request'] == prompt and preview['bytes'] <= 6000, 'Unexpected handoff packet.')
        check('megaworking-run-tests' not in packet and not (project / '.agents').exists(),
              'Preview must not pass or write the Skill.')
        if os.name == 'nt':
            check(agent_tools.launch_args('opencode', packet) == [*command, '--prompt', packet],
                  'The native launcher must select this binary and pass one intact prompt.')

        # Noninteractive receipt keeps the test in CI-friendly terminals. It is not a TUI check.
        target, reply, tokens = session(command, project, 'handoff-target', packet)
        check(target != source, 'The target must be a new OpenCode session.')
        reply = re.sub(r'\A```(?:json)?\s*|\s*```\Z', '', reply)
        check(json.loads(reply) == {'request': prompt}, 'The new session did not recover the expected request.')
        print(json.dumps({'opencode': version, 'model': MODEL, 'packetBytes': preview['bytes'],
                          'skillDraftAtThree': True, 'freshSession': True, 'requestRecovered': True,
                          'lastStepTokens': tokens}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', type=lambda value: Path(value).resolve(strict=True))
    run(parser.parse_args().executable)
