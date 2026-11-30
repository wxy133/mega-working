from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import handoff as h
import workbench


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "repo"
        self.repo.mkdir()
        self.assertEqual(h.git(self.repo, "init", "-q").returncode, 0)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, HANDOFF_HOME=str(Path(temp.name) / "state")).start()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), workbench.Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def post(self, action, payload, **extra_headers):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=12)
        try:
            headers = {"Content-Type": "application/json", "Origin": self.origin, **extra_headers}
            body = json.dumps({"root": str(self.repo), **payload}).encode() if payload is not None else None
            client.request("POST", f"/api/{action}", body, headers)
            response = client.getresponse()
            return response.status, json.loads(response.read())
        finally:
            client.close()

    def test_preview_matches_cli_packet_without_writing_and_cannot_overwrite_newer_revision(self):
        status, empty = self.post("open", {})
        self.assertEqual(status, 200)
        self.assertEqual(empty["bytes"], 0)
        payload = {"task": {"base": 0, "goal": "Short task", "next": "Read the test"},
                   "source": "trae", "pins": ["No edits"]}
        status, preview = self.post("preview", payload)
        self.assertEqual(status, 200)
        path = h.location(self.repo.resolve())
        self.assertFalse(path.exists())
        status, saved = self.post("save", payload)
        self.assertEqual(status, 200)
        self.assertEqual(saved["packet"], preview["packet"])
        self.assertEqual(saved["bytes"], h.byte_count(h.build_prompt(h.load(path), h.snapshot(self.repo)) + "\n"))
        self.assertEqual(saved["task"]["base"], 1)
        self.assertEqual(self.post("save", payload)[0], 409)
        self.assertEqual(self.post("launch", {"base": 0, "target": "opencode"})[0], 409)
        self.assertEqual(h.load(path)["revision"], 1)

    def test_rejects_cross_origin_bad_host_and_arbitrary_launch(self):
        self.assertEqual(self.post("open", None, Origin="https://example.invalid")[0], 403)
        self.assertEqual(self.post("open", None, Host="example.invalid")[0], 403)
        with patch("workbench.launch") as launcher:
            self.assertEqual(self.post("launch", {"target": "arbitrary", "base": 0})[0], 400)
            launcher.assert_not_called()

    def test_agent_discovery_returns_only_known_statuses(self):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=12)
        self.addCleanup(client.close)
        with patch("workbench.discover_agents", return_value={"codex": True, "opencode": False, "trae": False}) as probe:
            client.request("GET", "/api/agents", headers={"Host": "example.invalid"})
            response = client.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
            probe.assert_not_called()
            client.request("GET", "/api/agents")
            response = client.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"codex": True, "opencode": False, "trae": False})
