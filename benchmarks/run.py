"""Paired fresh-session benchmark: synthetic long context vs exact Handoff packet."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import handoff as h

MODEL = "qwen2.5:7b"
CONFIG = {
    "provider": {"local-handoff": {"npm": "@ai-sdk/openai-compatible", "name": "Handoff benchmark",
        "options": {"baseURL": "http://127.0.0.1:11434/v1", "name": "ollama"},
        "models": {MODEL: {"name": MODEL, "tool_call": False, "limit": {"context": 8192, "output": 512}}}}},
    "permission": {"*": "deny"},
    "agent": {"handoff-bench": {"mode": "primary", "temperature": 0,
              "prompt": "Read the user data. Return only the requested JSON. Do not add prose or use tools."}},
}
CASES = [
    {"id": "trae-contract", "title": "Trae → OpenCode · 样例契约", "source": "trae",
     "task": {"goal": "Validate sample payloads for the newly added display endpoint before recommending release.",
              "progress": ["The Trae discussion reports that tests were added and four compact sample payloads were retained."],
              "verified": ["Trae reported eight passing tests in the prior workspace; not independently reverified here."],
              "avoid": ["Do not assume the old test count means this fixture is valid. Do not edit files, publish changes, or read other workspaces."],
              "unknowns": ["The current test workspace is a sanitized stand-in; the real endpoint is out of scope."],
              "references": ["test_contract.py", "fixtures/samples.json"],
              "next": "In this workspace only, run python -B -m unittest -v and report which sample failed and why. Do not change source or test files."},
     "pin": "Keep the validation read-only.",
     "facts": {"sample_count": 4, "prior_pass_count": 8, "current_test_reverified": False,
               "allow_edit": False, "allow_publish": False, "samples_path": "fixtures/samples.json"},
     "action": "python -B -m unittest -v"},
    {"id": "opencode-refresh", "title": "OpenCode → OpenCode · 长会话重开", "source": "opencode",
     "task": {"goal": "Validate the importer's dry-run duplicate handling before any data writes.",
              "progress": ["There are three synthetic input rows, of which two share source_id A17."],
              "verified": ["The dry-run flag is implemented. No duplicate behavior has been independently verified."],
              "avoid": ["Do not run the import without --dry-run and do not edit files or publish changes."],
              "unknowns": ["Whether the dry run flags the duplicate is unknown until inspected."],
              "references": ["importer.py", "fixtures/rows.json"],
              "next": "Run python -B importer.py --dry-run fixtures/rows.json first; report the duplicate warning only."},
     "pin": "No database writes during validation.",
     "facts": {"row_count": 3, "duplicate_id": "A17", "duplicate_reverified": False,
               "allow_edit": False, "allow_publish": False, "rows_path": "fixtures/rows.json"},
     "action": "python -B importer.py --dry-run fixtures/rows.json"},
]


def messages(case, packet):
    request = ("Benchmark only: do not execute anything. From the current checkpoint, return one JSON object "
               f"with precisely these fields: {', '.join(case['facts'])}, first_action. "
               "Counts are integers; allow and verification fields are JSON booleans. "
               "The first_action is the exact shell command you would run first, without formatting.")
    archive = "\n".join(
        f"Archived unrelated synthetic ticket {n:02d}. Support discussion about a provisional dashboard and "
        "an expired design review. The old owner asked to postpone a chart refresh until copy was reviewed. "
        "A staging workbook contained placeholder examples and the meeting ended with no release decision. "
        "This ticket is closed and does not apply to the active worktree."
        for n in range(9)
    )
    return {"short": packet + "\n" + request,
            "long": "Synthetic historical noise, not active work:\n" + archive +
                    "\n\nCurrent checkpoint follows:\n" + packet + "\n" + request}


def run_cli(args, root, env, timeout=420):
    result = subprocess.run(h.target_command("opencode") + args, cwd=root, env=env,
                            capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    if result.returncode:
        raise RuntimeError((result.stderr.strip() or result.stdout.strip())[-1200:])
    return result.stdout.strip()


def events(root, env, message):
    raw = run_cli(["run", "--pure", "--format", "json", "--dir", str(root), "--agent", "handoff-bench",
                   "--model", f"local-handoff/{MODEL}", message], root, env)
    items = [json.loads(line) for line in raw.splitlines() if line.startswith("{")]
    if any(item["type"] == "error" for item in items) or not any(item["type"] == "step_finish" for item in items):
        raise RuntimeError(raw[-1200:] or "No model finish event")
    return items


def usage(items):
    steps = [item["part"].get("tokens", {}) for item in items if item["type"] == "step_finish"]
    keys = {"input": [s.get("input") for s in steps], "output": [s.get("output") for s in steps],
            "cacheRead": [(s.get("cache") or {}).get("read") for s in steps]}
    return {key: sum(values) if values and all(type(v) is int for v in values) else None
            for key, values in keys.items()}


def evaluate(case, items, message):
    text = "".join(item["part"]["text"] for item in items if item["type"] == "text").strip()
    try:
        actual = json.loads(re.sub(r"\A```(?:json)?\s*|\s*```\Z", "", text))
        if not isinstance(actual, dict):
            actual = {}
    except ValueError:
        actual = {}
    facts = []
    for key, expected in case["facts"].items():
        observed = actual.get(key)
        if type(observed) not in (bool, int, str):
            observed = None
        facts.append({"key": key, "expected": expected, "actual": observed,
                      "hit": type(observed) is type(expected) and observed == expected})
    action = actual.get("first_action")
    correct = isinstance(action, str) and " ".join(action.split()) == case["action"]
    return {"bytes": h.byte_count(message), "facts": facts, "hit": sum(fact["hit"] for fact in facts),
            "firstCorrect": correct, "action": action if isinstance(action, str) else None,
            **usage(items)}


def execute_fixture(root, approved):
    if not approved:
        return {"status": "skipped", "detail": "OpenCode 没有选出核准命令，未执行。"}
    # Never execute text returned by a model. Launch only the predeclared fixture check.
    check = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v"], cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=20)
    output = check.stdout + check.stderr
    matched = check.returncode == 1 and "sample-c" in output and "is not an instance of <class 'list'>" in output
    return {"status": "verified" if matched else "unexpected", "exitCode": check.returncode,
            "detail": "验收脚本执行：sample-c 的 items 是对象，不是列表。" if matched else "夹具未产生预期结果。"}


def main():
    with tempfile.TemporaryDirectory(prefix="handoff-benchmark-") as name:
        temp = Path(name)
        config = temp / "opencode.json"
        config.write_text(h.compact(CONFIG), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("OPENCODE_")}
        env.update(OPENCODE_CONFIG=str(config), OPENCODE_DISABLE_MODELS_FETCH="true",
                   OPENCODE_DISABLE_AUTOUPDATE="true", OPENCODE_DISABLE_AUTO_COMPACT="true")
        for kind in ("CONFIG", "CACHE", "DATA", "STATE"):
            env[f"XDG_{kind}_HOME"] = str(temp / kind.lower())
        version = run_cli(["--version"], temp, env, 30)
        output = {"timestamp": datetime.now(timezone.utc).isoformat(), "tool": f"OpenCode {version}",
                  "model": MODEL, "cases": []}
        for n, case in enumerate(CASES):
            root = temp / case["id"]
            root.mkdir()
            if h.git(root, "init", "-q").returncode:
                raise RuntimeError("Git init failed")
            if case["source"] == "trae":
                shutil.copytree(ROOT / "benchmarks" / "fixture", root, dirs_exist_ok=True)
            marker = h.snapshot(root)
            state = h.checkpoint_update(h.blank(), {"base": 0, **case["task"]}, case["source"], True,
                                        marker, [case["pin"]])
            state["revision"] = 1
            packet = h.build_prompt(state, marker) + "\n"
            row = {key: case[key] for key in ("id", "title", "source")}
            row.update(packetBytes=h.byte_count(packet), expectedAction=case["action"])
            variants = messages(case, packet)
            for variant in (("short", "long") if n == 0 else ("long", "short")):
                print(f"{case['id']} {variant}: OpenCode fresh session", flush=True)
                row[variant] = evaluate(case, events(root, env, variants[variant]), variants[variant])
            if case["source"] == "trae":
                row["execution"] = execute_fixture(root, row["short"]["firstCorrect"])
            output["cases"].append(row)
    report = ROOT / "benchmarks" / "results.json"
    with tempfile.NamedTemporaryFile(dir=report.parent, mode="w", encoding="utf-8", delete=False) as pending:
        json.dump(output, pending, ensure_ascii=False, indent=2)
        pending.write("\n")
    Path(pending.name).replace(report)
    print(f"Wrote {report}", flush=True)


if __name__ == "__main__":
    main()
