# megaworking

**Switch coding agents without starting over.** Drag a session onto another agent, review the short handoff, and open a fresh session in the same local folder. If the chat has grown too long, hand it back to the same agent.

![Drag a demo session from Codex to OpenCode and confirm the handoff](assets/galaxy-demo.gif)

[Try the live demo](https://wxy133.github.io/mega-working/?lang=en) · [简体中文](README.md) · [Contribute](CONTRIBUTING.md) · [Benchmark notes](docs/acceptance.md)

[Reproduce a Codex ↔ OpenCode handoff](docs/acceptance.md#codex-opencode-round-trip) with real CLIs and local Ollama. Both directions were checked in fresh sessions using temporary projects and synthetic task facts, without using personal chats.

[Reproduce a Claude Code ↔ OpenCode handoff](docs/acceptance.md#claude-opencode-round-trip) in both directions. The receiving CLIs kept the original folder and recovered both task facts from 708- and 650-byte packets.

## Try it

**Windows x64:** Download `megaworking-windows-x64.zip` from [GitHub Releases](https://github.com/wxy133/mega-working/releases), extract it, and double-click `megaworking.cmd`. Close the command window to stop the map. No separate Python or Git install is needed; install and sign into your target agent separately. Interactive OpenCode V2 launch requires v0.3.3 or the current source; v0.3.2 uses copy for V2 targets.

To run from source, use Python 3.10+ and either clone or download the source. No Python packages or API keys are needed. Git enriches the handoff when present and is required by the separate Git checkpoint CLI.

```powershell
git clone https://github.com/wxy133/mega-working.git
cd mega-working
.\megaworking.cmd ui
```

Open **Demo (演示)** to try a handoff without installing an agent. In **Local (本机)** mode, select a detected agent, then drag a session from the list at the right. You can also use the arrow on a session to choose a recipient that is not installed.

| Tools | Read local sessions | Receive handoffs |
| --- | --- | --- |
| Codex CLI, Claude Code, OpenCode V1 | Yes | Fresh CLI session with the handoff in the original folder |
| OpenCode V2 | [Opt-in local service](docs/opencode-v2.md#setup) | On Windows, open a fresh session on that service in the original folder with a compatible V2 CLI; otherwise copy |
| Gemini CLI, Antigravity CLI, Cursor CLI, GitHub Copilot CLI | No | Fresh CLI session with the handoff in the original folder |
| Grok Build | No | Open CLI in the original folder, then paste the copied handoff |
| Trae | Explicit checkpoint import; no chat-store access | Copy the handoff to a new chat |
| Web chat tools, other tools | No | Copy the handoff to a new chat |

Automatic launch is currently Windows-only. Run `python3 handoff.py ui` on macOS or Linux for the demo and copy workflow. Claude Code was exercised non-interactively with a local model; Gemini / Antigravity and Grok are still covered primarily by fixtures and argument checks.

The [OpenCode V1](docs/acceptance.md#opencode-cli-round-trip) and [OpenCode V2](docs/acceptance.md#opencode-v2-round-trip) checks use real local session stores, test the three-request Skill threshold, and pass a handoff to a fresh `opencode run` session backed by local Ollama. The [V2 Windows terminal check](docs/acceptance.md#opencode-v2-windows) also exercises the actual interactive CLI.

The target picker distinguishes a missing CLI, an incompatible launcher, and a platform that requires manual launch. Install from the official docs and rescan, or copy the packet. If launching fails, the preview stays open so you can copy the same packet without redragging the session.

**Trae to Codex or OpenCode:** copy a small JSON checkpoint with `goal` and `next`, then run `megaworking.cmd capture trae --clipboard` from Trae's project terminal on Windows. Use the command's full path if it is not on your PATH. Open the Trae node and drag the new card. The directory comes from the terminal, not from Git or the JSON. [Example and data retention](docs/workflows.md#trae-capture).

## Save a repeated task as a Skill

When you prepare a handoff, megaworking looks for three independent requests of the same kind in the selected session. Supported routines include tests, review, diff summaries, linting, and local builds. Review the draft before saving it under `.agents/skills/` in the source project. No chat transcript, extra model call, background hook, or Skill text is added to the handoff. [Detection and test notes](docs/routines.md).

## What gets transferred

Only a bounded task packet, up to 6,000 UTF-8 bytes. The source chat is not moved or closed. The local service does not call a model to prepare a handoff or automatically send it to a browser chat. The selected agent uses its own account when you start a new session.

If the last request is only "continue" or "keep going", the preview can include one recent earlier request as unverified task evidence. The service stays within the selected session, stops at known compaction boundaries, and drops the optional excerpt if it would exceed the packet budget.

Want to improve an adapter or share a reproducible test? See the [contribution guide](CONTRIBUTING.md). The original code and documentation use the [MIT license](LICENSE).
