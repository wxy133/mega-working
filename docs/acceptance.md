# 交接验收

<a id="read-only-review-recheck"></a>

## Git 状态没变，也要复核旧审查 / Recheck past reviews

在临时仓库里，样例文件先被编辑为两个不同的 ID，随后再次编辑为两个相同的 ID。两次交接读取到的分支、HEAD、改动数量和文件列表相同。回归测试确认：旧报告仍标记为未核实，接手方收到复核当前文件的提示，即使任务仅要求只读审查。无需额外操作，也不把文件内容放进交接包。

An already-modified file can change again without changing the Git summary. This check exercises the packet, not an agent's response. The packet does not hash the worktree, verify the historical result, or grant the recipient any permissions.

~~~powershell
python -m unittest discover -s tests -p test_agent_sessions.py -k test_read_only_handoff_requires_recheck_when_git_summary_matches
~~~

<a id="codex-opencode-round-trip"></a>

## Codex 与 OpenCode 双向接手

2026-11-30 在 Windows x64 上测试，Codex CLI `0.171.0-alpha.13.2`、OpenCode `1.19.6`，两个工具都使用本机 Ollama 的 `qwen2.5:7b`。测试用两个临时项目和独立的会话存储，不读取个人会话。每个方向都由真实来源 CLI 写入一个合成会话，megaworking 读出最近任务和目录，再让另一工具在同一目录开新会话。接手方收到交接包和一条固定的验收提问，用两个预设事实来评分：夹具 ID 和是否允许编辑。

| 方向 | 交接包 | 预设事实 | 接收端报告的 token |
| --- | ---: | ---: | --- |
| Codex → OpenCode | 800 UTF-8 字节 | 2/2 | `input`: 353；`cache.read`: 3；`output`: 20 |
| OpenCode → Codex | 655 UTF-8 字节 | 2/2 | `input_tokens`: 1,311；`cached_input_tokens`: 1,011；`output_tokens`: 20 |

验收同时检查两个工具确实各自写入新会话记录、来源会话仍在、项目夹具文件没有变化。调用的是非交互 CLI，不验证拖拽后 Windows 交互终端的呈现，也不使用云模型账号。每个方向各跑一次；保留两端各自报告的字段，数量包含测试提问及工具自身上下文，不是纯包分词，也不能拿来计算工具间的成本差。结果不代表其他版本或真实项目命中率。

已安装对应 CLI 和 Ollama `qwen2.5:7b` 时可复跑。传入实际的两个可执行文件路径，CPU 本机模型可能需要数分钟。

```powershell
python scripts/check_cross_agent.py C:\path\to\codex.exe C:\path\to\opencode.exe
```

<a id="claude-opencode-round-trip"></a>

## Claude Code 与 OpenCode 双向接手

2026-11-30 在 Windows x64 上用官方 **Claude Code `2.1.332`**、**OpenCode `1.19.6`** 和本机 Ollama `qwen2.5:7b` 验证。两条路径都从真实来源 CLI 写入临时会话开始，再由 megaworking 读取本机存储。接收 CLI 在原目录开新会话，读取短包与同一条评分提问，恢复重复 ID 和「不允许编辑」这两个事实。验收同时检查源会话仍在、工作目录内的夹具未变。

| 方向 / Direction | 短包 / Packet | 事实 / Facts | 接收端 token / Receiver tokens |
| --- | ---: | ---: | --- |
| Claude Code → OpenCode | 708 UTF-8 字节 | 2/2（两次均通过） | `input`: 336–338；`cache.read`: 3；`output`: 20 |
| OpenCode → Claude Code | 650 UTF-8 字节 | 2/2（两次均通过） | `input_tokens`: 488–490；`cache_read_input_tokens`: 3；`output_tokens`: 20 |

同一组测试完整复跑两次，只使用合成数据，不登录云账号。表中 token 是各自 CLI 报告的原始字段，包含工具自身提示和评分提问，不是纯短包分词，也不代表实际项目的命中率、计费量或两个工具的成本差。这里只验证非交互 CLI，不验证 Claude Code 首次登录、交互终端或云模型。

复跑需要支持 Anthropic 兼容接口的本机 Ollama、`qwen2.5:7b`、Claude Code CLI 和 OpenCode V1 CLI。Claude Code 在 Windows 找不到 Git Bash 时，先将 `CLAUDE_CODE_GIT_BASH_PATH` 设为本机 `bash.exe` 的完整路径。

```powershell
python scripts/check_claude_handoff.py C:\path\to\claude.exe C:\path\to\opencode.exe
```

<a id="gemini-cli-handoff"></a>

## Gemini CLI → OpenCode

2026-11-30 在 Windows x64 上用官方 **Gemini CLI `0.71.1`**、**OpenCode `1.19.6`** 和本机 Ollama `qwen2.5:7b` 验证。Gemini CLI 对着隔离的回环测试服务发送合成请求，服务只回复 `PENDING`，因此任务事实不能从它的回答中取得。Gemini CLI 自己写出 JSONL 会话；megaworking 验证 `.project_root` 与会话的目录哈希匹配，再提取选中会话的短包。不会读取 Gemini 账号或发起 Gemini 云模型请求。

真实 Gemini CLI 的第 2 次独立请求没有 Skill 草稿，第 3 次才出现，预览不写文件。然后在同一个源会话提出任务，再单独说 `Continue`。OpenCode 从同一目录开新会话，两项事实（重复 ID `G61`、禁止编辑）均恢复，项目文件未改动。短包 **680 UTF-8 字节**；接收端报告 327 个输入 token、3 个缓存读取 token、20 个输出 token。数字是单个合成任务的接收端观测，不是 Gemini 模型计费或实际项目准确率。

仅支持可验证原目录的 Gemini CLI JSONL 主会话，不读旧 `.json`、子会话或 Antigravity 存储。预览最多读取尾部 1 MiB，不跨识别到的撤回边界；若 Gemini 会话加入了其他目录，交接仍从原项目目录启动。不覆盖 Gemini 的交互接收、云端登录或其他版本。

复跑需要 Node.js 20+、官方 Gemini CLI 包中的 `bundle/gemini.js`、OpenCode V1 CLI 和本机 Ollama `qwen2.5:7b`：

```powershell
python scripts/check_gemini_handoff.py C:\path\to\bundle\gemini.js C:\path\to\opencode.exe
```

### 长请求末尾约束 / Constraints at the end of a long request

2026-12-02，用同一版本的真实 Gemini CLI 写入超过 5,000 字符的纯文本任务，末尾要求「不要修改文件」，下一条只说 `Continue`。当前源码在 **1,546 字节**的短包中保留了目标与末尾约束，并提示中段已省略。确认原目录、项目文件未改动。带附件或未完整读取的请求不使用首尾保留；脱敏在摘录前。仍只读最近窗口，总包上限不变。

Run the source-side check without OpenCode or a model account. This validates the packet, not a receiver answer or token savings. The attempted OpenCode model step timed out in this check.

```powershell
python scripts/check_gemini_handoff.py C:\path\to\bundle\gemini.js --long-request --packet-only
```

### OpenCode → Gemini CLI（隔离终端）

同日在 Windows x64，用真实 OpenCode `1.19.6` 写入合成来源会话。将星图启动过程接到隔离的 ConPTY，明确指定官方 Gemini CLI `0.71.1` 的 npm bundle，关闭其自身重启并响应终端探测。通过回环 Gemini 模拟服务，在原目录看到一个新的 Gemini JSONL 会话，首条用户提示与 **613 字节**的交接包一致（比较时统一换行），项目文件未改。这只验证隔离终端中的提示送达，不验证普通安装发现、默认 Gemini 终端重启、云登录或真实 Gemini 模型的回答。

<a id="opencode-cli-round-trip"></a>

## OpenCode CLI 合成会话接手

2026-11-30 在 Windows x64 上用真实的 **OpenCode `1.19.6`** 和本机 Ollama `qwen2.5:7b` 测试。脚本在临时目录创建并继续一个会话，发出三条独立的 `Run tests` 请求，关闭 Agent 的工具权限。megaworking 从 OpenCode 的本机 SQLite 读取该会话和原目录；第 2 条请求后不出现 Skill 草稿，第 3 条才出现；预览既不写入 Skill，也不把它放进交接包。

随后脚本把原样交接包通过标准输入提交给另一个真实的 `opencode run` 新会话，确认会话 ID 不同，并恢复了最近请求。该次交接包 **600 UTF-8 字节**（临时路径长度会影响大小）；最后一步 OpenCode 报告 281 个输入 token、3 个缓存读取 token、7 个输出 token。这是一例合成验收，不代表真实项目命中率或平均 token 消耗；验证了 Windows 启动参数，没有自动操作交互式 TUI，也没有测试 OpenCode V2 或云端账号。

复跑需要 OpenCode CLI 和本机 Ollama 的 `qwen2.5:7b`，无需使用自己的对话或登录云模型。首次启动 OpenCode 可能为提供方加载依赖。

```powershell
python scripts/check_opencode_handoff.py C:\path\to\opencode.exe
```

<a id="opencode-v2-round-trip"></a>

## OpenCode V2 会话接手

2026-11-30 在 Windows x64 用官方 **OpenCode `2.4.3`**、本机 Ollama `qwen2.5:7b` 实测。脚本启动独立的、密码保护的回环服务，在临时目录创建合成源会话。megaworking 从 V2 API 读取会话，第 2 条独立 `Run tests` 后没有 Skill 草稿，第 3 条才有，预览不写文件，也不把 Skill 或重复请求加入交接包。随后只用短包在同一目录创建新的 `opencode run` 会话，并检查是否恢复最近「Continue」之前的任务。

结果：**652 UTF-8 字节，命中 2/2 个预设事实**（重复 ID `A17`、禁止编辑）。接收端最后一步报告：363 输入 token、3 缓存读取 token、20 输出 token。只测了一个合成任务，不代表平均成本或实际项目命中率。覆盖 V2 的 CLI 接收，不覆盖 Windows 交互式终端或云端账号。

```powershell
python scripts/check_opencode_v2.py C:\path\to\opencode.exe
```

<a id="opencode-v2-windows"></a>

### Windows 交互终端

同一天用 `2.4.3` 在 Windows 伪终端执行了真实交互式 CLI。验收从 megaworking 的确认接口调用启动逻辑，检查指定服务（不是默认实例）创建了新会话且保留原目录。服务记录的用户输入与 **652 字节**预览逐字相同，无需粘贴或按回车；新会话恢复了 **2/2 个预设事实**，最后一步报告 366 输入 token、3 缓存读取 token、20 输出 token。测试使用本机模型和临时合成会话，不代表所有终端、账号或模型。

复跑需 Windows、OpenCode V2、Ollama `qwen2.5:7b` 和测试依赖 `pywinpty`（应用运行本身不需要）：

```powershell
python scripts/check_opencode_v2.py C:\path\to\opencode.exe --interactive
```

<a id="opencode-v2-managed"></a>

### 自动识别后台服务 / Managed-service discovery

2026-12-01，在 Windows x64 用真实 OpenCode `2.4.3`、本机 Ollama `qwen2.5:7b` 和隔离的默认启动方式 `opencode service start` 复跑交互终端。不给 megaworking 设置 OpenCode 的 URL、密码或可执行文件覆盖项。它自动列出临时服务里的来源会话，确认交接后在同一服务、原目录创建独立会话。原样交付 **652 字节**，接手方恢复 **2/2 个预设事实**；最后一步报告 360 输入 token、3 缓存读取 token、20 输出 token。只测了一个合成任务，不代表生产环境命中率、实际计费或独立用户试用。

Windows x64, OpenCode `2.4.3`, local Ollama `qwen2.5:7b`, one synthetic run on 2026-12-01. The app discovered the isolated service with no OpenCode connection settings, opened a fresh interactive session in the original directory, and delivered the same 652-byte packet. The receiver recovered 2/2 scripted facts. This is not a production accuracy result or an external pilot.

```powershell
python scripts/check_opencode_v2.py C:\path\to\opencode.exe --managed --interactive
```

<a id="opencode-v2-codex-windows"></a>

## OpenCode V2 → Codex Windows 应用附带的 CLI

2026-12-01，在 Windows x64 用 OpenCode `2.4.3` 和 Codex CLI `0.171.0-alpha.13.2` 验证。v0.3.8 能找到这个桌面版自带的 CLI，但默认启动报告本地包不完整并退出。v0.3.9 在确认交接时先检查已注册应用所带 CLI 的帮助；支持 `--no-daemon` 才加此参数。独立安装的 CLI 不变。修复后 Codex 在原目录创建交互会话并收到 **652 字节**的短包，OpenCode 来源会话和样例项目均未改变。

On Windows, the registered desktop bundle could be found but its CLI exited during default daemon startup. With v0.3.9, the installed CLI started in the original folder and recorded the reviewed **652-byte packet** as a user message in a fresh interactive session. This is a synthetic maintainer check of launch and delivery, not a Codex model accuracy, token, or external pilot result.

On Windows with OpenCode V2, the registered Codex app, local Ollama `qwen2.5:7b` for the source fixture, and `pywinpty`, run:

```powershell
python scripts/check_opencode_v2.py C:\path\to\opencode.exe --managed --codex
```

<a id="long-request-tail"></a>

### 长请求末尾的约束 / Constraints at the end of a long request

v0.3.10 在 Codex 和 OpenCode V2 的完整纯文本请求被截短时保留首尾，并标明中段省略。当前请求仍最多 950 UTF-8 字节，只有「继续」时的此前请求仍最多 650 字节，总包仍最多 6,000 字节。脱敏先于摘录；带附件或未完整读取的请求不启用这项处理。并非所有约束都会留下，确认前仍需核对预览。

With `--long-request`, the fixture puts `Do not edit files.` at the end of a long duplicate-ID request, then sends a bare `Continue`. On Windows x64 with OpenCode `2.4.3` and the registered Codex CLI `0.171.0-alpha.13.2`, the **1,253-byte** packet kept both the goal and that final constraint, and reached a fresh interactive Codex session in the original folder. The source session and synthetic directory remained intact. This checks delivery, not the Codex model's response, general token usage, or external adoption.

```powershell
python scripts/check_opencode_v2.py C:\path\to\opencode.exe --managed --codex --long-request
```

In a separate run with `--managed --interactive --long-request`, a fresh OpenCode V2 session in the original folder received the same-sized packet and recovered **2/2** scripted facts: duplicate ID A17 and edits not allowed. The local model was `qwen2.5:7b`. OpenCode reported 468 input tokens, 3 cache reads, and 20 output tokens for the final step. This single sample is not a token-savings comparison.

<a id="bare-continue"></a>

## 只有「继续」时的对照 / Bare "Continue" comparison

The source session ends with `Continue` after a concrete request to check duplicate ID A17 without editing files. The source agent replies only `PENDING`. Two fresh OpenCode sessions receive the same handoff, except one also gets the previous specific user request, marked unverified. Tools are disabled in both receiving sessions. On OpenCode `1.19.6` with local Ollama `qwen2.5:7b`, the receiver recovered **0/2** facts without that line and **2/2** with it. This is one synthetic comparison, not a general accuracy or token-savings claim. Run the command below to reproduce it; see the table for payload size and receiving-side token counts.

`--compare-follow-up` 在同一个合成源会话中先提出「检查重复 ID A17，禁止修改文件」，随后只说 `Continue`。来源 Agent 被固定为只回复 `PENDING`，标题不包含任务事实。两个新的 `opencode run` 会话分别收到原始交接包和去掉「此前任务线索」的同一份交接包。检查新会话能否恢复重复 ID 和禁止编辑这两个预设事实；工具权限全关，不执行任务。

```powershell
python scripts/check_opencode_handoff.py C:\path\to\opencode.exe --compare-follow-up
```

2026-11-30，用 Windows x64 的 OpenCode `1.19.6` 和本机 Ollama `qwen2.5:7b` 各跑一次：

| 交接包 | 事实命中 | UTF-8 字节 | 输入 token（含缓存读取） | 输出 token |
| --- | ---: | ---: | ---: | ---: |
| 不含此前任务线索 | 0/2 | 576 | 303 | 13 |
| 含一条此前任务线索 | 2/2 | 681 | 328 | 14 |

两组仅差一条任务线索；token 是接收端最后一步报告的 `input + cache.read`，不含源会话，也不等于计费 token。只测了一条合成任务，不是跨项目命中率。添加线索用少量额外输入换取可恢复的事实，没有带入整段历史。

## 本机记录

采集于 2026-11-27。OpenCode `1.14.21`，Ollama `qwen2.5:7b`。每一列都通过真实 OpenCode CLI 创建独立的新会话，每个场景各跑一次。所有模型工具权限关闭。

| 场景 | 短包大小 | 关键事实 短 / 长 | 首个动作 短 / 长 | 输入 token 短 / 长 | 输出 token 短 / 长 |
| --- | ---: | --- | --- | ---: | ---: |
| Trae → OpenCode：真实 Trae 对话脱敏后整理的样例契约 | 1,508 B | 6/6 · 6/6 | 对 · 对 | 594 · 1,183 | 69 · 69 |
| OpenCode → OpenCode：合成的长会话重开场景 | 1,335 B | 6/6 · 6/6 | 对 · 对 | 554 · 1,143 | 73 · 73 |
| 合计 | | 12/12 · 12/12 | 2/2 · 2/2 | 1,148 · 2,326 | 142 · 142 |

Trae 场景中，模型提议的是 `python -B -m unittest -v`。验收脚本随后在隔离夹具中独立运行预先核准的命令，确认 `sample-c` 的 `items` 是对象而不是列表。这是对下一步有效性的验证，不是模型自己调用工具，也不是原项目的测试结果。

桌面和窄屏通过了浏览器交互检查：短草稿导入、拒绝非 JSON 或超长内容、保存、按预算预览、复制、固定约束持久化、新任务清理、结果刷新和评分明细。CLI 回归检查反复保存仍只有一份检查点，旧字段被替换而非累加。

## 口径与限制

- 长版是在同一份交接包前加合成干扰文本，两个版本的评分提问完全相同。模型调用前不注入旧聊天，也不把真实历史发给模型。
- 命中是预设字段和值均匹配；动作是预设首条命令匹配，仅归一化空白。两个场景不能代表真实项目命中率。
- 输入 token 从 OpenCode `step_finish` 的 `tokens.input` 加 `tokens.cache.read` 得出，输出取 `tokens.output`。含接收端的系统提示和评分提问，不含来源侧提炼、后续文件读取或工具调用。估算工具开销时不能把这个对照直接换算为总项目成本。
- Trae 没有自动提炼调用或透明会话 API 接入；本次验收使用人工脱敏提炼。Codex 的登录和模型执行不在这组对照里，不能视为 Codex 端到端验收已通过。

## 复跑

需要 PATH 上的 OpenCode CLI 和本地运行的 Ollama（已安装 `qwen2.5:7b`）。脚本使用临时 Git 仓库和隔离的 OpenCode 目录，不修改用户的对话或模型配置。OpenCode 首次解析提供方插件时可能需要联网安装，模型请求指向本机 Ollama。

```powershell
# From the cloned megaworking repository root:
python benchmarks/run.py
python -m unittest discover -s tests -v
```

原始验收数据保存在 [`benchmarks/results.json`](../benchmarks/results.json)，不占用星图界面。
