import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import handoff


class LogicTests(unittest.TestCase):
    def test_launch_starts_fresh_and_keeps_checkpoint_out_of_process_arguments(self):
        state = {"task": {"goal": "private value"}, "revision": 7}
        root = Path.cwd()
        for target in ("codex", "opencode", "codex", "opencode"):
            with self.subTest(target=target), patch("handoff.target_command", return_value=[target]), \
                    patch("handoff.subprocess.run") as child:
                child.return_value.returncode = 0
                self.assertEqual(handoff.open_target(root, state, target, False), 0)
                argv = child.call_args.args[0]
                self.assertEqual(child.call_args.kwargs["cwd"], root)
                self.assertEqual(argv[1:-1], ["--prompt"] if target == "opencode" else [])
                self.assertNotIn("private value", " ".join(argv))
                self.assertIn("--revision", argv[-1])
                self.assertIn("7", argv[-1])
                self.assertNotIn("resume", argv[:-1])
                self.assertNotIn("--continue", argv[:-1])

    def test_prompt_enforces_exact_byte_limit_including_newline(self):
        git = {"branch": "main", "head": "123", "changes": 1, "sample": ['\\' * 100], "status_hash": "a"}
        state = {"task": {"goal": "abc"}, "source": "manual", "git": git, "pins": [], "revision": 1}
        prompt = handoff.build_prompt(state, git)
        cap = handoff.byte_count(prompt + "\n") - 1
        with patch("handoff.PROMPT_LIMIT", cap):
            shrunk = handoff.build_prompt(state, git)
            self.assertLessEqual(handoff.byte_count(shrunk + "\n"), cap)
            self.assertNotIn('"sample"', shrunk)
        with patch("handoff.PROMPT_LIMIT", 1):
            with self.assertRaises(handoff.HandoffError):
                handoff.build_prompt(state, git)

    def test_single_writer_lock_releases(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "checkpoint.json"
            with handoff.locked(path):
                with self.assertRaises(handoff.HandoffError):
                    with handoff.locked(path):
                        self.fail("a second writer acquired the lock")
            with handoff.locked(path):
                handoff.store(path, handoff.blank())
            self.assertEqual(handoff.load(path)["revision"], 1)


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="handoff test ")
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "repo with spaces"
        self.repo.mkdir()
        self.env = dict(os.environ, HANDOFF_HOME=str(self.base / "state"))
        self.git("init", "-b", "main")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, capture_output=True, check=True)

    def cli(self, *args, update=None, cwd=None, ok=True):
        result = subprocess.run([sys.executable, str(handoff.APP), *args], env=self.env, cwd=cwd or self.repo,
                                input=json.dumps(update, ensure_ascii=False).encode("utf-8") if update else b"",
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode == 0, ok, result.stderr.decode("utf-8", "replace"))
        return result.stdout if ok else result.stderr

    def status(self, **kwargs):
        return json.loads(self.cli("status", **kwargs))

    def notes(self, **kwargs):
        raw = self.cli("prompt", **kwargs)
        self.assertLessEqual(len(raw), handoff.PROMPT_LIMIT)
        return json.loads(raw.split(b"\n", 1)[1])

    def seed(self):
        self.cli("save", "--source", "codex", update={"base": self.status()["revision"], "goal": "Add export",
                 "next": "Run the export test", "progress": ["Wrote the export test"], "verified": ["3 passed"]})

    def test_rolling_updates_keep_pins_without_retaining_history(self):
        pin = "\u4e0d\u8981\u4fee\u6539\u516c\u5171 API"
        self.cli("pin", "add", pin)
        self.seed()
        for index in range(12):
            target = "opencode" if index % 2 == 0 else "codex"
            current = self.status()
            self.cli("save", "--source", target,
                     update={"base": current["revision"], "progress": [f"latest-{index:02}"]})
        state_path = Path(self.status()["file"])
        stored = state_path.read_bytes()
        self.assertNotIn(b"latest-00", stored)
        self.assertNotIn(b"Wrote the export test", stored)
        self.assertEqual(list(state_path.parent.glob("*.json")), [state_path])
        result = self.notes()
        self.assertEqual(result["pins"], [pin])
        self.assertEqual(result["task"]["progress"], ["latest-11"])
        self.assertEqual(result["task"]["verified"], ["3 passed"])
        self.assertEqual(self.git("status", "--porcelain").stdout, b"")

    def test_save_rejects_stale_or_oversized_updates_without_data_loss(self):
        self.seed()
        previous = self.status()["revision"]
        checkpoint = Path(self.status()["file"])
        baseline = checkpoint.read_bytes()
        self.assertIn(b"Expected base", self.cli("save", update={"base": 0, "next": "Discard"}, ok=False))
        self.assertIn(b"exceeds", self.cli("save", update={"base": previous, "next": "\u5de5" * 200}, ok=False))
        oversized = {key: ["x" * size] * 5 for key, size in handoff.FIELDS.items() if key not in handoff.SCALARS}
        self.assertIn(b"Checkpoint exceeds", self.cli("save", update={"base": previous, **oversized}, ok=False))
        self.assertEqual(checkpoint.read_bytes(), baseline)

    def test_dirty_worktree_and_revision_mismatch(self):
        self.seed()
        revision = self.status()["revision"]
        (self.repo / "unfinished.txt").write_text("keep", encoding="utf-8")
        self.assertEqual(self.notes()["git_now"]["sample"], ["?? unfinished.txt"])
        self.assertTrue(self.notes()["git_markers_changed"])
        self.cli("pin", "add", "Do not touch unfinished.txt")
        self.assertIn(b"Checkpoint changed", self.cli("prompt", "--revision", str(revision), ok=False))
        self.assertEqual((self.repo / "unfinished.txt").read_text(encoding="utf-8"), "keep")

    def test_new_task_preserves_pins_not_previous_task(self):
        self.seed()
        self.cli("pin", "add", "Only edit scoped code")
        data = json.loads(self.cli("draft", "--new-task"))
        data.update(goal="Write docs", next="Check examples")
        self.cli("save", "--new-task", update=data)
        notes = self.notes()
        self.assertEqual(notes["task"]["verified"], [])
        self.assertEqual(notes["task"]["goal"], "Write docs")
        self.assertEqual(notes["pins"], ["Only edit scoped code"])

    def test_linked_git_worktrees_do_not_share_state(self):
        self.git("-c", "user.name=Tester", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-m", "initial")
        self.seed()
        linked = self.base / "linked"
        self.git("worktree", "add", "--detach", str(linked))
        self.assertFalse(self.status(cwd=linked)["has_task"])
        self.assertNotEqual(self.status()["file"], self.status(cwd=linked)["file"])

    def test_skill_idempotency_and_no_overwrite(self):
        self.cli("init")
        self.cli("init")
        skill = self.repo / ".agents" / "skills" / "handoff" / "SKILL.md"
        self.assertIn("Do not read old session logs", skill.read_text(encoding="utf-8"))
        skill.write_text("custom skill", encoding="utf-8")
        self.assertIn(b"was not overwritten", self.cli("init", ok=False))
        self.assertEqual(skill.read_text(encoding="utf-8"), "custom skill")

    def test_utf8_bom_file_and_subdirectory_identity(self):
        subfolder = self.repo / "subfolder"
        subfolder.mkdir()
        data = {"base": 0, "goal": "\u4ea4\u63a5", "next": "Check README"}
        source = self.base / "draft.json"
        source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")
        self.cli("save", "--file", str(source), cwd=subfolder)
        self.assertEqual(self.notes()["task"]["goal"], data["goal"])
        self.assertEqual(self.status()["file"], self.status(cwd=subfolder)["file"])

    def test_trae_checkpoint_is_available_to_a_new_codex_session(self):
        self.cli("save", "--source", "trae", update={"base": 0, "goal": "Verify the display endpoint",
                 "next": "Validate the sample payloads", "verified": ["Previous run: 8 tests passed"]})
        notes = self.notes()
        self.assertEqual(notes["source"], "trae")
        self.assertEqual(notes["task"]["next"], "Validate the sample payloads")
        self.cli("continue", "trae", ok=False)


if __name__ == "__main__":
    unittest.main()
