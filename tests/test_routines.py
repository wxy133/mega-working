import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import routines as r


class RoutineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        self.root.mkdir()
        env = patch.dict(os.environ, MEGAWORKING_HOME=str(self.root.parent / "local-state"))
        env.start()
        self.addCleanup(env.stop)
        self.key = "run-tests"
        self.path = r.skill_path(self.root, self.key)

    def test_threshold_deduplicates_and_does_not_persist_prompt(self):
        r.configure(self.root, "opencode", True)
        r.configure(self.root, "codex", True)
        r.observe(self.root, "opencode", "s:m1", "Run the test suite.")
        r.observe(self.root, "opencode", "s:m1", "Run the test suite.")
        r.observe(self.root, "codex", "s:t2", "\u8bf7\u8fd0\u884c\u9879\u76ee\u6d4b\u8bd5")
        self.assertFalse(self.path.exists())
        self.assertEqual(r.status(self.root)["rows"][0]["count"], 2)
        r.observe(self.root, "opencode", "s:m3", "Please run the full test suite")
        self.assertEqual(r.status(self.root)["rows"][0]["state"], "ready")
        self.assertEqual(self.path.read_text(encoding="utf-8"), r.skill_content(self.key))
        self.assertNotIn(b"Run the test suite.", r.state_path(self.root).read_bytes())
        self.assertNotIn(b"s:m1", r.state_path(self.root).read_bytes())

    def test_focus_on_known_scope_and_pause(self):
        for prompt in ("Do not run tests", "Run test suite for module A", "Run tests; upload logs", "Run tests\nRun tests", "Run tests?", "x" * 181):
            self.assertIsNone(r.identify(prompt), prompt)
        r.observe(self.root, "opencode", "s:u0", "Run tests")
        self.assertFalse(r.state_path(self.root).exists())
        r.configure(self.root, "opencode", True)
        r.configure(self.root, "opencode", False)
        r.observe(self.root, "opencode", "s:u1", "Run tests")
        self.assertEqual(r.status(self.root)["rows"][0]["count"], 0)

    def test_existing_configs_and_edited_skills_are_preserved(self):
        codex = self.root / ".codex" / "hooks.json"
        original = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "existing"}]}]}}
        r.write_new(codex, json.dumps(original))
        for _ in range(2):
            r.configure(self.root, "codex", True)
        config = json.loads(codex.read_text(encoding="utf-8"))
        self.assertEqual(config["hooks"]["Stop"], original["hooks"]["Stop"])
        self.assertEqual(len(config["hooks"]["UserPromptSubmit"]), 1)
        for i in range(3):
            r.observe(self.root, "codex", f"s:t{i}", "Run tests")
        self.path.write_text("User changes", encoding="utf-8")
        r.ignore(self.root, self.key, True)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "User changes")
        r.ignore(self.root, self.key, False)
        self.assertEqual(r.status(self.root)["rows"][0]["state"], "existing")

    def test_ignoring_generated_file_removes_only_the_unchanged_file(self):
        r.configure(self.root, "opencode", True)
        for i in range(3):
            r.observe(self.root, "opencode", str(i), "Run tests")
        r.ignore(self.root, self.key, True)
        self.assertFalse(self.path.exists())
        r.observe(self.root, "opencode", "new", "Run tests")
        self.assertEqual(r.status(self.root)["rows"][0]["state"], "ignored")
