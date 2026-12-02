<p align="center">
  <img src="assets/handoff-icon.svg" width="104" height="104" alt="megaworking icon" />
</p>
<h1 align="center">megaworking</h1>
<p align="center"><strong>换工具不掉进度，开新会话不背历史。</strong></p>
<p align="center">Codex · OpenCode · Trae · Claude Code · Gemini CLI · Grok Build · 更多</p>
<p align="center">
  <a href="https://wxy133.github.io/mega-working/?lang=zh"><strong>在线试玩</strong></a> · <a href="https://github.com/wxy133/mega-working/releases/download/v0.3.10/megaworking-windows-x64.zip">Windows 下载</a> · <a href="#compatibility">工具兼容性</a> ·
  <a href="docs/team-pilot.md#zh">团队试点</a> · <a href="https://github.com/wxy133/mega-working/issues/1">帮测一个 Agent</a> · <a href="README.en.md">English</a>
</p>
<p align="center">
  <a href="https://github.com/wxy133/mega-working/actions/workflows/tests.yml"><img src="https://github.com/wxy133/mega-working/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-246e52" alt="MIT license"></a>
</p>

<img src="assets/galaxy-demo.gif" width="100%" alt="演示：把星图右侧的 Codex 会话拖向 OpenCode，确认交接预览后发送。" />

**把会话拖向另一个 Agent，在原项目继续。** 对话已经太长？拖回同一个 Agent，就能带着短交接包开一场新会话。源会话不变，也不需要重新填 Git 地址。

动图使用演示数据。megaworking 在本机整理交接包，限制为 **6,000 UTF-8 字节**，不发送全量历史，也不另调模型做总结。

**Gemini CLI 也能作为交接来源。** 在 Windows 的合成任务里，Gemini 会话最后只剩一句「Continue」。**680 字节**的交接包让新开的 OpenCode 会话在原目录找回两项任务事实。[查看实验条件与复跑命令](docs/acceptance.md#gemini-cli-handoff)。

<a id="use-cases"></a>

## 使用场景

| 场景 | 操作 | 结果 |
| --- | --- | --- |
| 准备从 Codex 切到 OpenCode | 把 Codex 会话拖到 OpenCode | OpenCode 在同一目录开新会话 |
| OpenCode 聊太长，开个干净会话 | 把会话拖回 OpenCode | 不更换工具，也不重读旧对话 |
| OpenCode 切回 Codex，或 Codex 同工具重开 | 把会话拖到 Codex | Codex 在会话原目录接手 |
| Trae 的现有任务接到 Codex | 在 Trae 项目终端[导入短检查点](docs/workflows.md#trae-capture)，再把卡片拖给 Codex | 自动使用终端的项目目录，不读 Trae 聊天库 |

<a id="quick-start"></a>

## 快速开始

**Windows x64：** [下载 v0.3.10 便携版 ZIP](https://github.com/wxy133/mega-working/releases/download/v0.3.10/megaworking-windows-x64.zip)，完整解压后双击 `megaworking.cmd`。不需要另装 Python 或 Git；目标 Agent 须已安装且能正常使用。已安装 Codex Windows 应用、但 PATH 里没配置 Codex CLI 时，星图会尝试寻找应用自带的 CLI。星图默认跟随浏览器语言，右上角可切换中英文。[版本说明与校验值](https://github.com/wxy133/mega-working/releases/tag/v0.3.10) · [所有版本](https://github.com/wxy133/mega-working/releases)

**只想手动交接，不装桌面版？** 可选 [Agensi 上的独立付费交接 Skill](https://www.agensi.io/skills/megaworking-handoff-coding-agent-checkpoints)，把当前任务整理成一段可复制到新会话的检查点。它不读本机历史，也不启动 Agent。开源星图免费，无需购买 Skill。

从源码运行需要 **Python 3.10+**，不需要装 Python 包或提供 API 密钥。以下用 Git 获取源码，也可以在 GitHub 下载源码 ZIP。Git 可用时会补充项目信息；只有独立的 Git 检查点 CLI 把 Git 作为必需项。

```powershell
git clone https://github.com/wxy133/mega-working.git
cd mega-working
.\megaworking.cmd ui
```

先试[在线星图](https://wxy133.github.io/mega-working/?lang=zh)，不用安装 Python 或 Agent。在线版只用演示会话；交接本机项目需要运行本机版。macOS / Linux 可用 `python3 handoff.py ui` 体验星图和复制流程。

1. 点击 Codex、OpenCode、Claude Code 或 Gemini CLI，在星图右缘选择本机会话。卡片使用来源工具记录的工作目录，不必先打开项目或填 Git 地址。
2. 把卡片拖到目标 Agent，或点击卡片箭头打开预览。核对识别的目录、简短任务线索和载荷大小。来源和目标可以相同。
3. 确认后，支持的 CLI 在 Windows 上从原目录启动新会话。目标还没安装，或只能使用网页时，从同一个预览选择复制交接包。

便携版双击启动时自动选一个空闲的本机端口。从命令行运行 `ui` 时默认监听 `127.0.0.1:8765`，也可以指定 `ui --port 8770`。`Ctrl+C` 停止；`--no-browser` 只启动服务。

<a id="compatibility"></a>

## 工具兼容性

「演示」使用明确标注的样例会话，包含两次、三次重复记录的例子。演示交接不会启动 Agent、写文件或查询真实配额。

「本机」显示新检测到的工具节点。「工具目录」和交接预览区分未找到 CLI、启动入口不兼容及当前系统不支持自动启动。未安装的目标仍可复制，或从预览打开官方文档并重新检测。装好后如果还是找不到，重新打开终端并启动 megaworking，让服务拿到新的 `PATH`。启动失败时预览不会关闭，仍可复制同一份交接包。

| 工具 | 读取本机会话 | 接收方式 |
| --- | --- | --- |
| Codex CLI、Claude Code、OpenCode V1 | 支持 | 在原目录启动交互式新会话，并传入短交接包 |
| OpenCode V2 | v0.3.6 自动识别运行中的本机后台服务，也可[指定本机服务](docs/opencode-v2.md#setup) | Windows 使用 V2 CLI 在已识别的服务和原目录开新会话；没有兼容 CLI 时可复制 |
| Gemini CLI | [已实测 0.71.1 JSONL 主会话](docs/acceptance.md#gemini-cli-handoff)，需 v0.3.4 或当前源码 | 在原目录启动交互式新会话，并传入短交接包 |
| Antigravity CLI、Cursor CLI、独立 GitHub Copilot CLI | 未接入 | 在原目录启动交互式新会话，并传入短交接包 |
| Grok Build | 未接入 | 在原目录启动 CLI，同时复制交接包，手动粘贴 |
| Trae | [手动导入的检查点](docs/workflows.md#trae-capture)，不读取 Trae 历史 | 只复制交接包 |
| Claude / Grok / Gemini / ChatGPT 网页版、其他工具 | 未接入 | 只复制交接包，不模拟网页输入，不自动上传 |

Google 在 2026 年 6 月 18 日将 Gemini CLI 的免费和 Google One 用户迁至 [Antigravity CLI](https://antigravity.google/docs/getting-started?tab=cli)，两者在目录里分开列出。VS Code 内的 Copilot 不等同于独立 GitHub Copilot CLI。Claude Code 已完成非交互 CLI 双向实测；Gemini 已验证为交接来源。Gemini 交互接收、Antigravity 和 Grok 仍主要核对了启动参数。

会话列表仅读取本地索引或会话文件开头；预览才从选中会话提取少量近期任务线索，不复制历史、不写入 Agent 存储，也不调用额外的模型。Git 信息能取到时才加入交接包，不是前置条件。无法确认原目录的会话不生成交接包。真实配额尚未接入。可复跑 [OpenCode 1.19.6 合成会话接手](docs/acceptance.md#opencode-cli-round-trip) 或阅读 [短包与长输入对照](docs/acceptance.md#本机记录)。

当最近请求只有「继续」「Please continue」等短句时，预览会尝试另带一条近期任务请求，标为「此前任务线索（未复验）」。只在同一会话、可确认的范围内回看，最多补 650 字节文字；不跨已识别的压缩边界，也不挤占交接包的必需字段。

已经定好的决策或核对线索不在近期摘录里？拖放后展开 **补充交接**，填入一行决策（如「保留现有 API」）或一行核对线索（如「改动在 `relay.py`，运行 `pytest -q` 核对」），交接包会在后台自动更新。补充只随本次交接发送，和当前 Git 信息分开，不视作工具已复验的结果，也不用于生成 Skill。总上限仍是 6,000 UTF-8 字节；超限会报错，不会截掉你写的补充。留空就沿用原流程。

## 交接时沉淀 Skill

同一个会话里多次说「运行项目测试」？交接预览发现至少 **3 次独立请求**，就会显示可审阅的 Skill 草稿。点「保存到项目」才会写入 `.agents/skills/`；不保存也能照常交接。草稿只用内置流程模板，不保留聊天原文、不装钩子、不占交接包预算。当前支持 Codex、OpenCode、Claude Code 和 Gemini CLI 的五类明确任务，详见 [识别范围与复跑方法](docs/routines.md)。

## 团队试点

**团队经常切换 Agent？** [试一次样例交接](docs/team-pilot.md#zh)，到[试点讨论](https://github.com/wxy133/mega-working/discussions/6)回一行结果或最先卡住的步骤。手动对照可选，不收试点费，不需要提交真实聊天记录。

## CLI 与项目 Skill

从**要交接的 Git 项目**执行。把下方的 `C:\path\to\mega-working` 换成实际克隆位置：

```powershell
& 'C:\path\to\mega-working\handoff.cmd' doctor
& 'C:\path\to\mega-working\handoff.cmd' init
```

`init` 写入 `.agents/skills/handoff/SKILL.md` 作为两端共享的项目 Skill，不更改全局配置或覆盖已有 Skill。这个文件含本机绝对路径，建议不提交。若当前会话没发现刚安装的 Skill，可以手动让它读取这个文件，或在开启下一会话后使用。

在当前对话发：

```text
使用 handoff Skill 保存当前任务检查点。只保存仍然有效的约束、已验证的结果和明确的下一步；不要读取旧对话日志。
```

看到保存的版本号后，从**同一 Git 工作区**的终端执行：

```powershell
& 'C:\path\to\mega-working\handoff.cmd' continue opencode
# 或打开一个全新的 Codex 会话：
& 'C:\path\to\mega-working\handoff.cmd' continue codex
```

想先看将提供给接手方的内容，运行 `handoff.cmd prompt`。无法自动启动时，直接在新的目标会话里提交 `prompt` 的输出。启动和续接都不会关闭旧会话。macOS/Linux 可使用 `python3 /path/to/mega-working/handoff.py`，见 [流程图与手动方案](docs/workflows.md)。

<a id="architecture"></a>

## 工作原理

| 层 | 保留的内容 | 不做什么 |
| --- | --- | --- |
| 固定约束 `pin` | 用户维护的工作区规则，换任务也保留 | 不交给每次摘要重新改写 |
| 当前检查点 `save` | 每个 Git 工作树一份，只更新被提交的字段；版本校验后原子写入 | 不追加旧版本，不读或复制 CLI 历史 |
| 接手载荷 `prompt` | 检查点、固定约束、当前 Git 标记和最多五条变动样本 | 不附完整 diff 或终端日志，不超过 **6,000 UTF-8 字节** |
| 新会话 `continue` | 用目标工具的普通启动入口，只传读取命令和检查点版本 | 不传原会话 ID，不把检查点文本放入进程参数 |

一个工作树同时只维护一个当前任务。并发保存会拒绝陈旧版本；链接的 Git worktree 不共享检查点。`git status` 的相同标记不证明文件内容没变化，所以接手方仍需核对相关文件。

## 常用命令

| 命令 | 用途 |
| --- | --- |
| `pin add "不要修改公共 API"` / `pin list` / `pin remove 1` | 维护不该丢失的规则 |
| `status` / `draft` | 看存储路径、版本，或取得当前 JSON |
| `save --source manual --file draft.json` | 不依赖 Skill，手动更新检查点 |
| `capture trae --clipboard` | 把短 JSON 变成星图 Trae 卡片，使用当前终端目录，不要求 Git |
| `save --source trae --file draft.json` | 保存旧版 CLI 的 Git 工作树检查点，不出现在星图 |
| `draft --new-task` / `save --new-task --file draft.json` | 显式换任务，保留固定约束 |
| `continue opencode --dry-run` | 核对真实启动参数，不启动模型 |

<a id="boundaries"></a>

## 数据与边界

- Windows 初次使用默认写入 `%LOCALAPPDATA%\megaworking\worktrees`；已有 `%LOCALAPPDATA%\Handoff` 则继续使用以保留存量检查点。可用 `MEGAWORKING_HOME` 覆盖。检查点是本机明文，不存于 Git 项目内。产品本身不发送模型请求；目标工具按其模型与隐私设置处理。不要把密钥、令牌或私密日志放进检查点。
- **6,000 UTF-8 字节是序列化载荷硬上限，不是 token 承诺。** 模型分词、系统提示、启动指令和后续工具读取另算。超长任务更新会被拒绝，不会悄悄截掉关键约束。Windows 剪贴板可能把 LF 转成 CRLF，界面预算对应序列化原文。
- 星图可读取仍可用的 Codex / OpenCode / Claude Code / Gemini CLI 会话。独立 `handoff.cmd continue` 命令仍使用手动检查点，仅支持 Codex 和 OpenCode；也可用 `draft` 根据现有文件、Git 状态和已知事实补一份。megaworking 不监测上下文用量，也不会在用户发起交接之前自动关闭或重开会话。

## 实测与贡献

已用真实 CLI、本机模型和合成任务复跑 [Codex ↔ OpenCode](docs/acceptance.md#codex-opencode-round-trip) 与 [Claude Code ↔ OpenCode](docs/acceptance.md#claude-opencode-round-trip)。兼容性以各场景的验收范围为准；欢迎在 [兼容性征集](https://github.com/wxy133/mega-working/issues/1) 补一个真实终端的结果。

```powershell
python -m unittest discover -s tests -v
```

在两个 OpenCode 接收端实验中，短包输入 **1,148 tokens**，添加合成干扰历史的对照输入 **2,326 tokens**；两组都命中 **12/12 项预设事实**，选对 **2/2 个首步**。这是小样本对照，不是所有工具的节省比例或接手准确率。详见 [验收说明](docs/acceptance.md)。

如果新会话丢了任务、约束或验证状态，可以用 [交接内容反馈表](https://github.com/wxy133/mega-working/issues/new?template=handoff-quality.yml) 区分是预览少提取了一条，还是接手方没遵守。欢迎按 [贡献指南](CONTRIBUTING.md) 提交适配器、兼容性修复和可复跑示例。反馈时请用合成数据，不要提交真实对话。

项目说明的组织方式和「交接而非搬运历史」思路参考了 [OceanBase PowerContext](https://github.com/oceanbase/powercontext)。Handoff 是独立实现，不依赖 PowerContext，也不是其 fork。

项目代码和文档采用 [MIT](LICENSE)。工具标识和 Lucide 图标见 [第三方说明](THIRD_PARTY_NOTICES.md)。
