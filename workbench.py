"""Loopback workbench for the same checkpoints used by the CLI."""

import csv
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import sqlite3
import subprocess
import threading
import webbrowser

import agent_sessions
import agent_tools
import handoff as h
import opencode_v2
import routines


WEB = h.APP.parent / "web"
REPORT = h.APP.parent / "benchmarks" / "results.json"
STATIC = {"/": (WEB / "index.html", "text/html; charset=utf-8"),
          "/app.css": (WEB / "app.css", "text/css; charset=utf-8"),
          "/app.js": (WEB / "app.js", "text/javascript; charset=utf-8"),
          "/galaxy.css": (WEB / "galaxy.css", "text/css; charset=utf-8"),
          "/galaxy.js": (WEB / "galaxy.js", "text/javascript; charset=utf-8"),
          "/agent-codex.png": (WEB / "agent-codex.png", "image/png"),
          "/agent-trae.png": (WEB / "agent-trae.png", "image/png"),
          "/icons.svg": (WEB / "icons.svg", "image/svg+xml"),
          "/icon.svg": (h.APP.parent / "assets" / "handoff-icon.svg", "image/svg+xml")}


def discover_agents(probes=None, *, local_opencode=False):
    if probes is None:
        probes = {key: agent_tools.probe(key) for key, tool in agent_tools.TOOLS.items() if tool.command}
    agents = {key: detected for key, (detected, _) in probes.items()}
    if local_opencode or opencode_v2.configured():
        agents['opencode'] = True
    agents["trae"] = False
    if os.name != "nt":
        return agents
    import winreg

    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, uninstall, 0, winreg.KEY_READ | view) as key:
                    for index in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            with winreg.OpenKey(key, winreg.EnumKey(key, index)) as entry:
                                name = winreg.QueryValueEx(entry, "DisplayName")[0].strip().casefold()
                                if name in {"trae", "trae cn"}:
                                    agents["trae"] = True
                                    return agents
                        except (OSError, AttributeError):
                            continue
            except OSError:
                continue
    try:
        tasklist = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "tasklist.exe"
        result = subprocess.run([str(tasklist), "/FO", "CSV", "/NH"], capture_output=True,
                                text=True, errors="replace", timeout=4, creationflags=subprocess.CREATE_NO_WINDOW)
        agents["trae"] = any(row and row[0].casefold() in {"trae.exe", "trae cn.exe"}
                            for row in csv.reader(result.stdout.splitlines()))
    except (OSError, subprocess.TimeoutExpired):
        pass
    return agents


def describe(root, state, current):
    packet = h.build_prompt(state, current) + "\n" if state["task"] else ""
    return {"root": str(root), "task": h.draft(state, False), "pins": state["pins"],
            "source": state.get("source", "manual"), "savedAt": state.get("saved_at"),
            "git": current, "packet": packet, "bytes": h.byte_count(packet)}


def launch(root, state, target):
    if os.name != "nt":
        raise h.HandoffError("此系统请复制交接包，在目标工具的新会话中提交。")
    subprocess.Popen(h.target_args(state, target), cwd=root, creationflags=subprocess.CREATE_NEW_CONSOLE)


def launch_session(preview, target):
    if os.name != "nt":
        raise h.HandoffError("此系统请复制交接包，在目标工具的新会话中提交。",
                             "Auto-launch is unavailable on this system. Copy the packet into a fresh session.")
    options = {}
    client = opencode_v2.active_client() if target == 'opencode' else None
    if target == 'opencode' and (source := preview.get('sourceService')) and (not client or source != client.identity):
        raise h.HandoffError('OpenCode 本机服务已更换，请重新读取会话或复制交接包。',
                             'The local OpenCode service changed. Reload the sessions or copy the packet.')
    if client:
        args, options['env'] = opencode_v2.launch_args(agent_tools.probe('opencode')[1], preview['packet'], client=client)
    else:
        args = agent_tools.launch_args(target, preview['packet'])
    try:
        process = subprocess.Popen(args, cwd=preview["directory"], creationflags=subprocess.CREATE_NEW_CONSOLE,
                                   shell=False, **options)
    except OSError:
        raise h.HandoffError("无法启动目标工具。请重新检测，或复制交接包后手动打开。",
                             "Could not start the target. Rescan, or copy the packet and open it manually.") from None
    try:
        code = process.wait(timeout=0.35)
    except subprocess.TimeoutExpired:
        return
    if code:
        raise h.HandoffError(f"目标工具启动后退出（退出码 {code}）。请检查目标工具，或复制交接包。",
                             f"The target exited with code {code}. Check the target tool or copy the packet.")


def mutate(action, data):
    if action == "sessions":
        return agent_sessions.list_sessions(data.get("agent"))
    if action in {"session-preview", "session-launch", "session-save-skill"}:
        notes = agent_sessions.normalize_handoff_notes(data.get("notes", {}))
        preview = agent_sessions.prepare(data.get("agent"), data.get("id"), with_skills=action != "session-launch",
                                         handoff_notes=notes)
        if action == "session-preview":
            preview.pop('sourceService', None)
            return preview
        if preview["stamp"] != data.get("stamp"):
            raise h.HandoffError("会话、交接补充或工作区状态已更新，请更新交接包后重试。",
                                 "The session, notes, or workspace changed. Refresh the packet and try again.")
        if action == "session-save-skill":
            key = data.get("key")
            skill = next((item for item in preview["skills"]["items"] if item["key"] == key), None)
            if not skill or skill["state"] == "blocked":
                raise h.HandoffError("此 Skill 草稿不可保存。交接仍可继续。",
                                     "This Skill draft cannot be saved. You can still hand off the session.")
            return {"state": routines.save_draft(Path(preview["skills"]["directory"]), key)}
        if not agent_tools.supports_launch(data.get("target")):
            raise h.HandoffError("请选择支持自动启动的目标。", "Choose a target that supports auto-launch.")
        launch_session(preview, data["target"])
        return {"launched": True}
    directory = data.get("root")
    if not isinstance(directory, str) or not Path(directory).is_absolute() or not Path(directory).is_dir():
        raise h.HandoffError("请输入本机 Git 工作目录的绝对路径。")
    root = h.workspace(Path(directory))
    if action == "routines":
        return routines.status(root)
    if action == "routine-tool":
        routines.configure(root, data.get("tool"), data.get("enabled"))
        return routines.status(root)
    if action == "routine-ignore":
        routines.ignore(root, data.get("key"), data.get("ignored"))
        return routines.status(root)
    current = h.snapshot(root)
    path = h.location(root)
    if action == "open":
        return describe(root, h.load(path), current)
    if action == "launch":
        target = data.get("target")
        base = data.get("base")
        if target not in h.TARGETS or type(base) is not int:
            raise h.HandoffError("请选择支持的目标和已保存的版本。")
        state = h.load(path)
        h.task_required(state, base)
        launch(root, state, target)
        return {"launched": True}
    source, task, pins = data.get("source"), data.get("task"), data.get("pins")
    if source not in h.SOURCES or not isinstance(task, dict) or not isinstance(pins, list):
        raise h.HandoffError("检查点格式不正确。")
    if action == "preview":
        state = h.checkpoint_update(h.load(path), task, source, False, current, pins)
        return describe(root, {**state, "revision": state["revision"] + 1}, current)
    with h.locked(path):
        state = h.checkpoint_update(h.load(path), task, source, False, current, pins)
        h.store(path, state)
    return describe(root, state, current)


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, mime, body):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, status=200):
        self.send_body(status, "application/json; charset=utf-8", h.compact(payload).encode("utf-8"))

    def valid_host(self):
        return self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_port}"]

    def do_GET(self):
        if not self.valid_host():
            return self.send_json({"error": "Invalid host"}, 403)
        route = "/" if self.path.startswith("/?") else self.path
        if route in STATIC:
            path, mime = STATIC[route]
            return self.send_body(200, mime, path.read_bytes())
        if self.path == "/api/boot":
            probes = {key: agent_tools.probe(key) for key, tool in agent_tools.TOOLS.items() if tool.command}
            states = {key: agent_tools.launcher_state(key, *probes.get(key, (False, None))) for key in agent_tools.TOOLS}
            local_opencode = not opencode_v2.configured() and opencode_v2.registered_client() is not None
            if local_opencode or opencode_v2.configured():
                if os.name != 'nt':
                    states['opencode'] = 'manual-platform'
                else:
                    states['opencode'] = 'ready' if opencode_v2.launcher(probes['opencode'][1]) else 'opencode-v2-required'
            launchers = {key: state == "ready" for key, state in states.items()}
            return self.send_json({"cwd": str(Path.cwd()), "limit": h.PROMPT_LIMIT, "launchers": launchers,
                                   "launcherStates": states, "agents": discover_agents(probes, local_opencode=local_opencode),
                                   "catalog": agent_tools.catalog(agent_sessions.SOURCES)})
        if self.path == "/api/agents":
            return self.send_json(discover_agents())
        if self.path == "/api/report":
            try:
                return self.send_json(json.loads(REPORT.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                return self.send_json(None)
        self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if not self.valid_host() or self.headers.get_all("Origin") != [origin]:
            return self.send_json({"error": "Invalid origin"}, 403)
        action = self.path.removeprefix("/api/")
        if self.path != f"/api/{action}" or action not in {
            "open", "save", "preview", "launch", "routines", "routine-tool", "routine-ignore",
            "sessions", "session-preview", "session-launch", "session-save-skill"
        }:
            return self.send_json({"error": "Not found"}, 404)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= h.INPUT_LIMIT or self.headers.get_content_type() != "application/json":
                return self.send_json({"error": "请求格式不正确，或超过大小限制。",
                                       "errorEn": "Invalid request format or request too large."}, 400)
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            self.send_json(mutate(action, data))
        except (ValueError, UnicodeError):
            self.send_json({"error": "请求格式不正确。", "errorEn": "Invalid request format."}, 400)
        except (h.HandoffError, OSError, sqlite3.Error) as exc:
            message = str(exc)
            payload = {"error": message}
            if isinstance(exc, h.HandoffError) and exc.english:
                payload["errorEn"] = exc.english
            self.send_json(payload, 409 if "revision" in message else 400)

    def setup(self):
        self.request.settimeout(15)
        super().setup()

    def log_message(self, *_):
        pass


def serve(port, no_browser=False):
    opencode_v2.isolate_password()
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        h.emit(url)
        if not no_browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        server.serve_forever()
    return 0
