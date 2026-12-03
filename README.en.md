# megaworking

**Switch coding agents without starting over.** Drag a session onto another agent, review the short handoff, and open a fresh session in the same local folder. If the chat has grown too long, hand it back to the same agent.

[Try the live demo](https://wxy133.github.io/mega-working/?lang=en) · [Windows download](https://github.com/wxy133/mega-working/releases/download/v0.3.11/megaworking-windows-x64.zip) · [Team pilot](docs/team-pilot.md#en) · [Help test an agent](https://github.com/wxy133/mega-working/issues/1) · [简体中文](README.md)

![Drag a demo session from Codex to OpenCode and confirm the handoff](assets/galaxy-demo.gif)

**Gemini CLI can also be a handoff source.** In a synthetic Windows test, a **680-byte** packet let a fresh OpenCode session recover two task facts behind a bare “Continue”, in the original folder. [See the test setup and reproduce it](docs/acceptance.md#gemini-cli-handoff).

## Try it

**Windows x64:** [Download the v0.3.11 portable ZIP](https://github.com/wxy133/mega-working/releases/download/v0.3.11/megaworking-windows-x64.zip), extract all files, and double-click `megaworking.cmd`. No separate Python or Git install is needed. Your target agent must be installed and ready to use. If Codex is already installed as a Windows app and no Codex CLI is on PATH, megaworking looks for the CLI bundled with the registered app. [Release notes and checksum](https://github.com/wxy133/mega-working/releases/tag/v0.3.11) · [All releases](https://github.com/wxy133/mega-working/releases)

**No desktop app needed?** The optional [paid session handoff Skill on Agensi](https://www.agensi.io/skills/megaworking-handoff-coding-agent-checkpoints) writes a short checkpoint to copy into a new chat. It neither reads local history nor launches agents. The local star map is free and doesn't require the Skill.

To run from source, use Python 3.10+ and either clone or download the source. No Python packages or API keys are needed. Git enriches the handoff when present and is required by the separate Git checkpoint CLI.

```powershell
git clone https://github.com/wxy133/mega-working.git
cd mega-working
.\megaworking.cmd ui
```

The local map follows your browser language; switch between English and Chinese at the top right. Open **Demo** to try a handoff without installing an agent. In **Local** mode, select a detected agent, then drag a session from the list at the right. You can also use the arrow on a session to choose a recipient that is not installed.

| Tools | Read local sessions | Receive handoffs |
| --- | --- | --- |
| Codex CLI, Claude Code, OpenCode V1 | Yes | Fresh CLI session with the handoff in the original folder |
| OpenCode V2 | v0.3.6 detects its running local background service, or [specify a local service](docs/opencode-v2.md#setup) | On Windows, open a fresh session on that service in the original folder with a compatible V2 CLI; otherwise copy |
| Gemini CLI | [Verified with 0.71.1 JSONL main sessions](docs/acceptance.md#gemini-cli-handoff), v0.3.4 or current source | Fresh CLI session with the handoff in the original folder |
| Antigravity CLI, Cursor CLI, GitHub Copilot CLI | No | Fresh CLI session with the handoff in the original folder |
| Grok Build | No | Open CLI in the original folder, then paste the copied handoff |
| Trae | Explicit checkpoint import; no chat-store access | Copy the handoff to a new chat |
| Web chat tools, other tools | No | Copy the handoff to a new chat |

Automatic launch is currently Windows-only. Run `python3 handoff.py ui` on macOS or Linux for the demo and copy workflow. Claude Code was exercised non-interactively with a local model, and Gemini CLI was exercised as a source. Interactive Gemini receipt, Antigravity, and Grok are primarily covered by launcher argument checks.

The [OpenCode V1](docs/acceptance.md#opencode-cli-round-trip) and [OpenCode V2](docs/acceptance.md#opencode-v2-round-trip) checks use real local session stores, test the three-request Skill threshold, and pass a handoff to a fresh `opencode run` session backed by local Ollama. The [V2 Windows terminal check](docs/acceptance.md#opencode-v2-windows) also exercises the actual interactive CLI.

The target picker distinguishes a missing CLI, an incompatible launcher, and a platform that requires manual launch. Install from the official docs and rescan, or copy the packet. If launching fails, the preview stays open so you can copy the same packet without redragging the session.

**Trae to Codex or OpenCode:** copy a small JSON checkpoint with `goal` and `next`, then run `megaworking.cmd capture trae --clipboard` from Trae's project terminal on Windows. Use the command's full path if it is not on your PATH. Open the Trae node and drag the new card. The directory comes from the terminal, not from Git or the JSON. [Example and data retention](docs/workflows.md#trae-capture).

## Save a repeated task as a Skill

When you prepare a handoff, megaworking looks for three independent requests of the same kind in the selected session. Supported routines include tests, review, diff summaries, linting, and local builds. Review the draft before saving it under `.agents/skills/` in the source project. No chat transcript, extra model call, background hook, or Skill text is added to the handoff. [Detection and test notes](docs/routines.md).

## Team pilot

**Switch agents as a team?** [Run one sample handoff](docs/team-pilot.md#en) and [share a one-line result](https://github.com/wxy133/mega-working/discussions/6), including where you got stuck. The manual comparison is optional. No private logs or pilot fee.

## What gets transferred

Only a bounded task packet, up to 6,000 UTF-8 bytes. The source chat is not moved or closed. The local service does not call a model to prepare a handoff or automatically send it to a browser chat. The selected agent uses its own account when you start a new session.

If the last request is only "continue" or "keep going", the preview can include one recent earlier request as unverified task evidence. The service stays within the selected session, stops at known compaction boundaries, and drops the optional excerpt if it would exceed the packet budget.

If older decisions or evidence aren't in the excerpt, open **Add handoff notes** after dropping a session. Add an agreed decision ("Keep the existing API") or evidence to check ("Changes are in `relay.py`; verify with `pytest -q`"). The packet updates automatically. These notes are for this handoff only, are not treated as verified results, and do not contribute to Skill detection. They share the 6,000-byte limit and are never silently truncated. Leave them blank for the original flow.

[Codex ↔ OpenCode](docs/acceptance.md#codex-opencode-round-trip) and [Claude Code ↔ OpenCode](docs/acceptance.md#claude-opencode-round-trip) were tested in both directions with real CLIs, local models, and synthetic tasks.

Did a decision, constraint, or verification detail get lost? [Report a synthetic example](https://github.com/wxy133/mega-working/issues/new?template=handoff-quality.yml) and say whether it was missing in the preview or ignored by the next agent. See the [contribution guide](CONTRIBUTING.md) for adapter changes and test cases. The original code and documentation use the [MIT license](LICENSE).
