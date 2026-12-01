"""Opt-in project routines. Only recipe IDs and event hashes are retained."""

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import unicodedata

import handoff as h


THRESHOLD = 3
TOOLS = ("opencode", "codex")
RECIPES = {
    "run-tests": ("运行项目测试", r"(?:(?:please )?run (?:the )?(?:project |full )?(?:tests|test suite)(?: again)?|"
                  r"(?:麻烦|帮我|请)?(?:再|重新)?(?:运行|跑)(?:一下|一遍)?(?:项目|全量|全部|完整)?(?:的)?测试(?:套件|用例)?(?:一下|一遍)?)",
                  "Run the repository test suite when the user requests project-wide testing.",
                  "Find the documented test command in the repository. Run it in this worktree. Report the command, counts, and first failure with evidence. Do not change files to make tests pass unless requested."),
    "review-changes": ("审查当前改动", r"(?:(?:please )?review (?:the |my )?(?:current |local |uncommitted )?(?:changes|diff)|"
                       r"(?:麻烦|帮我|请)?(?:做一次|再)?(?:审查|审阅|review|检查)(?:一下)?(?:当前|本次|我的|未提交的?)?(?:代码)?(?:改动|变更|修改|diff))",
                       "Review the current worktree diff for bugs and regressions when the user asks for a code review.",
                       "Inspect staged and unstaged changes with nearby code and tests. Report actionable findings by severity with file and line, followed by coverage gaps. Do not edit the worktree during a review."),
    "summarize-changes": ("总结当前改动", r"(?:(?:please )?summari[sz]e (?:the |my )?(?:current |local |uncommitted )?(?:changes|diff)|"
                          r"(?:麻烦|帮我|请)?总结(?:一下)?(?:当前|本次|我的|未提交的?)?(?:代码)?(?:改动|变更|修改|diff))",
                          "Summarize the current project changes when asked for a diff summary.",
                          "Inspect Git status and staged and unstaged diffs. Group changes by affected behavior and mention verification actually observed. Do not create a commit, publish, or edit files."),
    "check-lint": ("运行代码检查", r"(?:(?:please )?run (?:the )?(?:project )?(?:lint|linter|lint checks)|"
                   r"(?:麻烦|帮我|请)?(?:再|重新)?(?:运行|跑)(?:一下|一遍)?(?:项目)?(?:lint检查|代码检查|静态检查|lint))",
                   "Run project-wide lint checks when asked to check lint without making fixes.",
                   "Find the project lint command and run it in check mode, not auto-fix mode. Summarize failures with file and rule. Do not install dependencies or change files without authorization."),
    "build-project": ("构建本地项目", r"(?:(?:please )?(?:rebuild|build) (?:the )?project|"
                      r"(?:麻烦|帮我|请)?(?:再|重新)?(?:构建|编译)(?:一下|一遍)?(?:本地|当前|这个)?项目)",
                      "Build the current project locally when the user asks for a local project build.",
                      "Identify the documented local build command and run it. Report the result and any build failures. Never deploy, publish artifacts, or modify build configuration unless requested."),
}
MATCHERS = {key: re.compile(value[1]) for key, value in RECIPES.items()}


def identify(prompt):
    if not isinstance(prompt, str) or len(prompt) > 180 or "\n" in prompt or "\r" in prompt:
        return None
    text = " ".join(unicodedata.normalize("NFKC", prompt).lower().split()).rstrip(".!。！")
    # Ignore phrasing around a known whole-project request, never discard scope or qualifiers.
    text = re.sub(r"(?<=[\u3400-\u9fff]) +| +(?=[\u3400-\u9fff])", "", text)
    return next((key for key, pattern in MATCHERS.items() if pattern.fullmatch(text)), None)


def skill_name(key):
    return f"megaworking-{key}"


def skill_content(key):
    _, _, description, instructions = RECIPES[key]
    return (f"---\nname: {skill_name(key)}\ndescription: {description}\n---\n\n"
            f"{instructions}\n\nFollow the current request and tool permissions.\n")


def inside(root, *parts):
    path = root.joinpath(*parts)
    if path.resolve() != path or not path.is_relative_to(root):
        raise h.HandoffError("配置路径含符号链接，未写入项目。",
                             "The configuration path contains a symbolic link. Nothing was written to the project.")
    return path


def state_path(root):
    return h.location(root).with_name("routines.sqlite3")


def database(root, create=False):
    path = state_path(root)
    if not create and not path.is_file():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=3)
    if create:
        with db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tools (name TEXT PRIMARY KEY, enabled INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS recipes (kind TEXT PRIMARY KEY, count INTEGER NOT NULL DEFAULT 0,
                    generated INTEGER NOT NULL DEFAULT 0, ignored INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL);
            """)
    return db


def write_new(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as file:
        file.write(text)


def same_content(path, content):
    with path.open(encoding="utf-8") as file:
        return file.read(len(content) + 1) == content


def opencode_plugin(root):
    script = (h.APP.parent / "integrations" / "opencode-observer.js").read_text(encoding="utf-8")
    options = h.compact({"python": sys.executable, "script": str(h.APP), "root": str(root),
                         "home": str(h.location(root).parents[2])})
    return f"const config = {options};\n" + script


def codex_handler(root):
    args = ("flows", "observe", "codex", str(root), str(h.location(root).parents[2]))
    return {"type": "command", "command": h.shell_command(*args), "timeout": 8}


def add_codex_hook(root):
    path = inside(root, ".codex", "hooks.json")
    original = path.read_bytes() if path.exists() else None
    try:
        config = json.loads(original.decode("utf-8-sig")) if original is not None else {}
        groups = config.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
        if not isinstance(groups, list):
            raise ValueError
    except (ValueError, AttributeError) as exc:
        raise h.HandoffError("现有 .codex/hooks.json 格式无法安全合并，未修改。") from exc
    handler = codex_handler(root)
    if any(isinstance(group, dict) and isinstance(group.get("hooks"), list) and handler in group["hooks"] for group in groups):
        return
    groups.append({"hooks": [handler]})
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", newline="\n", delete=False) as output:
        output.write(payload)
    pending = Path(output.name)
    try:
        if (path.read_bytes() if path.exists() else None) != original:
            raise h.HandoffError("Codex Hook 配置已变动，请重试。")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def configure(root, tool, enabled):
    if tool not in TOOLS or type(enabled) is not bool:
        raise h.HandoffError("选择 OpenCode 或 Codex 的观察状态。")
    if enabled and tool == "codex":
        add_codex_hook(root)
    if enabled and tool == "opencode":
        path = inside(root, ".opencode", "plugins", "megaworking-observer.js")
        content = opencode_plugin(root)
        try:
            write_new(path, content)
        except FileExistsError:
            if not same_content(path, content):
                raise h.HandoffError("已有不同内容的 OpenCode 插件，未覆盖。") from None
    with closing(database(root, create=True)) as db, db:
        db.execute("INSERT OR REPLACE INTO tools VALUES (?, ?)", (tool, enabled))


def skill_path(root, key):
    return inside(root, ".agents", "skills", skill_name(key), "SKILL.md")


def drafts(root, counts):
    rows = []
    for key, count in counts.most_common():
        if count < THRESHOLD:
            break
        try:
            state = "existing" if skill_path(root, key).exists() else "draft"
        except (OSError, RuntimeError, h.HandoffError):
            state = "blocked"
        rows.append({"key": key, "title": RECIPES[key][0], "count": count, "state": state,
                     "path": f".agents/skills/{skill_name(key)}/SKILL.md", "text": skill_content(key)})
    return {"threshold": THRESHOLD, "best": max(counts.values(), default=0), "items": rows}


def save_draft(root, key):
    try:
        write_new(skill_path(root, key), skill_content(key))
    except FileExistsError:
        return "existing"
    except (OSError, RuntimeError) as exc:
        raise h.HandoffError("无法在原项目保存 Skill。交接仍可继续。",
                             "Could not save the Skill in the original project. You can still hand off the session.") from exc
    return "saved"


def observe(root, tool, event, prompt):
    key = identify(prompt)
    if key is None or tool not in TOOLS or not isinstance(event, str) or not 1 <= len(event) <= 400:
        return
    connection = database(root)
    if connection is None:
        return
    digest = hashlib.sha256(f"{tool}:{event}".encode("utf-8")).hexdigest()
    with closing(connection) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT enabled FROM tools WHERE name = ?", (tool,)).fetchone() != (1,):
            return
        if not db.execute("INSERT OR IGNORE INTO events(id) VALUES (?)", (digest,)).rowcount:
            return
        db.execute("DELETE FROM events WHERE seq <= (SELECT MAX(seq) - 512 FROM events)")
        db.execute("INSERT OR IGNORE INTO recipes(kind) VALUES (?)", (key,))
        db.execute("UPDATE recipes SET count = MIN(count + 1, 999999) WHERE kind = ? AND ignored = 0", (key,))
        count, generated, ignored = db.execute("SELECT count, generated, ignored FROM recipes WHERE kind = ?", (key,)).fetchone()
        if count >= THRESHOLD and not (generated or ignored):
            try:
                write_new(skill_path(root, key), skill_content(key))
            except (OSError, h.HandoffError):
                return
            db.execute("UPDATE recipes SET generated = 1 WHERE kind = ?", (key,))


def hook_event(root, tool, home):
    os.environ["MEGAWORKING_HOME"] = home
    try:
        data = h.read_json(sys.stdin.buffer, "Hook input")
        if tool == "codex":
            if data.get("hook_event_name") != "UserPromptSubmit" or data.get("agent_id") or data.get("subagent"):
                return
            ids = data.get("session_id"), data.get("turn_id")
            cwd = data.get("cwd")
            if not isinstance(cwd, str) or not Path(cwd).resolve().is_relative_to(root):
                return
            if identify(data.get("prompt")) is None or h.workspace(Path(cwd)) != root:
                return
        else:
            ids = data.get("sessionID"), data.get("messageID")
        if all(isinstance(value, str) and value for value in ids):
            observe(root, tool, ":".join(ids), data.get("prompt"))
    except (h.HandoffError, OSError, ValueError, sqlite3.Error):
        # A passive observer never blocks a turn or sends extra context.
        pass


def status(root):
    tools, recorded = {}, {}
    if (connection := database(root)) is not None:
        with closing(connection) as db:
            tools = dict(db.execute("SELECT name, enabled FROM tools"))
            recorded = {kind: (count, generated, ignored) for kind, count, generated, ignored in
                        db.execute("SELECT kind, count, generated, ignored FROM recipes")}
    rows = []
    for key, (title, _, _, _) in RECIPES.items():
        count, generated, ignored = recorded.get(key, (0, 0, 0))
        try:
            path = skill_path(root, key)
            exists = path.exists()
            state = ("ignored" if ignored else "ready" if exists and generated else
                     "existing" if exists else "removed" if generated else "blocked" if count >= THRESHOLD else "counting")
        except (h.HandoffError, OSError):
            state = "blocked"
        rows.append({"key": key, "title": title, "count": count, "state": state, "name": skill_name(key),
                     "path": f".agents/skills/{skill_name(key)}/SKILL.md", "template": skill_content(key)})
    return {"tools": {tool: bool(tools.get(tool)) for tool in TOOLS}, "threshold": THRESHOLD, "rows": rows}


def ignore(root, key, value):
    if not isinstance(key, str) or key not in RECIPES or type(value) is not bool:
        raise h.HandoffError("未知的流程或操作。")
    with closing(database(root, create=True)) as db, db:
        db.execute("INSERT OR IGNORE INTO recipes(kind) VALUES (?)", (key,))
        generated, = db.execute("SELECT generated FROM recipes WHERE kind = ?", (key,)).fetchone()
        path = skill_path(root, key)
        if value and generated and path.is_file() and same_content(path, skill_content(key)):
            path.unlink()
        db.execute("UPDATE recipes SET ignored = ?, count = 0, generated = 0 WHERE kind = ?", (value, key))
