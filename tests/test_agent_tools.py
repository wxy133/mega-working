import os
from pathlib import Path
import subprocess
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
            with self.subTest(target=target), patch('agent_tools._windows', return_value=True), patch(
                    'agent_tools.probe', return_value=(True, ['tool.exe'])):
                self.assertEqual(agent_tools.launch_args(target, packet),
                                 ['tool.exe'] + ([*flags, packet] if flags is not None else []))
        for target in ('grok-web', 'trae', 'other', 'arbitrary', []):
            with patch('agent_tools.probe') as probe, self.assertRaises(h.HandoffError):
                agent_tools.launch_args(target, packet)
                probe.assert_not_called()

    def test_known_cli_distinguishes_missing_shim_and_unsupported_platform(self):
        with tempfile.TemporaryDirectory() as temp, patch('agent_tools._windows', return_value=True), patch(
                'agent_tools._candidate_dirs', return_value=[Path(temp)]), patch(
                    'agent_tools._codex_package_roots', return_value=[]):
            self.assertEqual(agent_tools.launcher_state('codex', *agent_tools.probe('codex')), 'not-found')
            (Path(temp) / 'codex.cmd').touch()
            self.assertEqual(agent_tools.launcher_state('codex', *agent_tools.probe('codex')), 'unsupported-launcher')
            with self.assertRaisesRegex(h.HandoffError, '暂不兼容'):
                agent_tools.launch_args('codex', 'packet')
        with patch('agent_tools._windows', return_value=False), patch(
                'agent_tools.shutil.which', return_value=str(Path.home() / 'bin' / 'codex')):
            self.assertEqual(agent_tools.launcher_state('codex', *agent_tools.probe('codex')), 'manual-platform')

    def test_registered_codex_package_is_a_fallback_not_a_path_override(self):
        with tempfile.TemporaryDirectory() as temp, patch('agent_tools._windows', return_value=True):
            root = Path(temp)
            package = root / 'store package'
            bundled = package / 'app/resources/codex.exe'
            bundled.parent.mkdir(parents=True)
            bundled.touch()
            with patch('agent_tools._candidate_dirs', return_value=[root]), patch(
                    'agent_tools._codex_package_roots', return_value=[package]) as packages:
                self.assertEqual(agent_tools.probe('opencode'), (False, None))
                packages.assert_not_called()
                self.assertEqual(agent_tools.probe('codex'), (True, [str(bundled)]))
                packages.assert_called_once()
                direct = root / 'codex.exe'
                direct.touch()
                self.assertEqual(agent_tools.probe('codex'), (True, [str(direct)]))
                packages.assert_called_once()

    def test_codex_package_requires_one_known_executable(self):
        with tempfile.TemporaryDirectory() as temp, patch('agent_tools._windows', return_value=True), patch(
                'agent_tools._candidate_dirs', return_value=[]):
            root = Path(temp)
            with patch('agent_tools._codex_package_roots', return_value=[Path('relative')]):
                self.assertEqual(agent_tools.probe('codex'), (False, None))
            with patch('agent_tools._codex_package_roots', return_value=[root]):
                self.assertEqual(agent_tools.probe('codex'), (True, None))
            packages = [root / 'first', root / 'second']
            for package in packages:
                exe = package / 'app/resources/codex.exe'
                exe.parent.mkdir(parents=True)
                exe.touch()
            with patch('agent_tools._codex_package_roots', return_value=packages):
                self.assertEqual(agent_tools.probe('codex'), (True, None))

    def test_codex_only_checks_daemon_flag_for_the_registered_executable_at_launch(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp) / 'store package'
            bundled = package / 'app/resources/codex.exe'
            bundled.parent.mkdir(parents=True)
            bundled.touch()
            packet = 'line one\nline two'
            with patch('agent_tools._windows', return_value=True), patch(
                    'agent_tools._candidate_dirs', return_value=[]), patch(
                    'agent_tools._codex_package_roots', return_value=[package]), patch(
                    'agent_tools.subprocess.run') as run:
                self.assertEqual(agent_tools.probe('codex'), (True, [str(bundled)]))
                run.assert_not_called()
                run.return_value = subprocess.CompletedProcess([], 0, b'      --no-daemon\r\n', b'')
                self.assertEqual(agent_tools.launch_args('codex', packet), [str(bundled), '--no-daemon', packet])
                self.assertEqual(run.call_args.args[0], [str(bundled), '--help'])
                run.return_value = subprocess.CompletedProcess([], 0, b'      --no-alt-screen\n', b'')
                self.assertEqual(agent_tools.launch_args('codex', packet), [str(bundled), packet])
                run.side_effect = subprocess.TimeoutExpired('codex.exe', 3)
                self.assertEqual(agent_tools.launch_args('codex', packet), [str(bundled), packet])
                run.reset_mock()
                with patch('agent_tools.probe', return_value=(True, ['codex.exe'])):
                    self.assertEqual(agent_tools.launch_args('codex', packet), ['codex.exe', packet])
                run.assert_not_called()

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
            popen.return_value.wait.side_effect = subprocess.TimeoutExpired('claude.exe', 0.35)
            workbench.launch_session(preview, 'claude')
            popen.assert_called_once_with(['claude.exe', preview['packet']], cwd=preview['directory'],
                                          creationflags=workbench.subprocess.CREATE_NEW_CONSOLE, shell=False)

    @unittest.skipUnless(os.name == 'nt', 'Windows console launch')
    def test_launch_failures_leave_copy_fallback_without_disclosing_local_path(self):
        preview = {'packet': 'bounded\ncontext', 'directory': r'D:\real worktree'}
        with patch('agent_tools.probe', return_value=(True, ['claude.exe'])), patch('workbench.subprocess.Popen') as popen:
            popen.return_value.wait.return_value = 7
            with self.assertRaisesRegex(h.HandoffError, '退出码 7'):
                workbench.launch_session(preview, 'claude')
            popen.side_effect = OSError(preview['directory'])
            with self.assertRaises(h.HandoffError) as failure:
                workbench.launch_session(preview, 'claude')
            self.assertNotIn(preview['directory'], str(failure.exception))
            self.assertIn('复制交接包', str(failure.exception))
