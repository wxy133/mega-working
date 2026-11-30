import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import agent_tools
import handoff as h
import workbench


class AgentToolTests(unittest.TestCase):
    def test_windows_npm_entries_and_shims(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            trusted = root / 'npm'
            trusted.mkdir()
            vscode = root / 'copilot-shim'
            vscode.mkdir()
            (vscode / 'copilot.exe').touch()
            (trusted / 'node.exe').touch()
            (trusted / 'gemini.cmd').touch()
            (trusted / 'claude.cmd').touch()
            claude = trusted / 'node_modules/@anthropic-ai/claude-code/bin/claude.exe'
            claude.parent.mkdir(parents=True)
            claude.touch()
            with patch('agent_tools._windows', return_value=True), patch('agent_tools._candidate_dirs',
                                                                        return_value=[vscode, trusted, Path('.')]):
                self.assertEqual(agent_tools.probe('copilot'), (False, None))
                self.assertEqual(agent_tools.probe('gemini'), (True, None))
                with self.assertRaises(h.HandoffError):
                    agent_tools.launch_args('gemini', 'packet')
                gemini = trusted / 'node_modules/@google/gemini-cli/bundle/gemini.js'
                gemini.parent.mkdir(parents=True)
                gemini.touch()
                self.assertEqual(agent_tools.probe('gemini'), (True, [str(trusted / 'node.exe'), str(gemini)]))
                self.assertEqual(agent_tools.probe('claude'), (True, [str(claude)]))

    def test_new_interactive_target_argument_contracts(self):
        # A multi-line packet with Windows shell metacharacters is one literal argument.
        packet = 'Continue in the original folder.\n{"goal":"A & B | C % PATH"}\n'
        for target, flags in {'codex': [], 'opencode': ['--prompt'], 'claude': [],
                              'gemini': ['--prompt-interactive'], 'antigravity': ['-i'],
                              'cursor': [], 'copilot': ['-i'], 'grok': None}.items():
            with self.subTest(target=target), patch('agent_tools.probe', return_value=(True, ['tool.exe'])):
                self.assertEqual(agent_tools.launch_args(target, packet),
                                 ['tool.exe'] + ([*flags, packet] if flags is not None else []))
        for target in ('grok-web', 'trae', 'other', 'arbitrary', []):
            with patch('agent_tools.probe') as probe, self.assertRaises(h.HandoffError):
                agent_tools.launch_args(target, packet)
                probe.assert_not_called()

    def test_catalog_distinguishes_local_sources_launchers_and_web(self):
        catalog = agent_tools.catalog(workbench.agent_sessions.ADAPTERS)
        self.assertTrue(catalog['claude']['source'] and catalog['claude']['native'])
        self.assertTrue(catalog['grok']['native'] and catalog['grok']['paste'])
        self.assertFalse(catalog['grok']['source'])
        self.assertFalse(catalog['grok-web']['native'] or catalog['grok-web']['source'])

    @unittest.skipUnless(os.name == 'nt', 'Windows console launch')
    def test_starts_only_in_verified_directory(self):
        preview = {'packet': 'bounded\ncontext', 'directory': r'D:\real worktree'}
        with patch('agent_tools.probe', return_value=(True, ['claude.exe'])), patch('workbench.subprocess.Popen') as popen:
            workbench.launch_session(preview, 'claude')
            popen.assert_called_once_with(['claude.exe', preview['packet']], cwd=preview['directory'],
                                          creationflags=workbench.subprocess.CREATE_NEW_CONSOLE, shell=False)
