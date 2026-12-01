# megaworking 交接流程

## 星图：原目录，新会话

```mermaid
flowchart LR
    A[选择本机会话] --> B[拖向目标工具或同一工具]
    X[从 Trae 项目终端导入短检查点] --> B
    B --> C[识别原目录并生成短交接包]
    C --> D{确认交接预览}
    C -->|同一会话至少三次独立请求| S[生成 Skill 草稿]
    S -->|确认保存| T[在原项目新建 Skill]
    S -->|跳过| D
    T --> D
    D -->|取消| E[不启动，不复制]
    D -->|支持原生接手| F[在原目录启动新会话]
    D -->|网页或尚未安装| G[复制到目标新会话]
```

星图不会关闭或迁移旧会话。以下是需要显式保存检查点时可用的 CLI 路径。

<a id="context-quality"></a>

## 核对任务、决策和证据

交接预览把近期请求、来源 Agent 报告和当前 Git 状态分开。来源 Agent 说过「测试通过」并不代表已在当前工作目录重新跑过。旧决策也可能不在近期片段里；如果一条约束会改变接手方的动作，在原会话的最后一条请求里重申，再发起交接。

例如：「继续检查导出结果是否重复，先看 `tests/test_export.py`。只报告，不改文件。旧会话说测试通过，但还没在当前分支复验。」预览里核对**任务、不可修改的约束、待验证的结果**。接手方应先核对测试和当前工作区，不应把旧报告当成现状。

如果这类信息丢了，用 [交接内容反馈表](https://github.com/wxy133/mega-working/issues/new?template=handoff-quality.yml) 提交一份等价的合成任务。注明预览里是否已缺失，还是接手方没遵守它，方便我们定位是提取还是接收出了问题。

## 两种入口，一条交接路径

```mermaid
flowchart LR
    A[旧会话: Codex 或 OpenCode] --> B{需要接手?}
    B -->|换工具| C[保存当前任务]
    B -->|长会话减负| C
    C --> D[用旧检查点和新增事实更新]
    P[固定用户约束] --> E[(本机单份短检查点)]
    D --> E
    E --> F[目标工具的新会话]
    F --> G{检查相关文件和 Git 状态}
    G -->|证据匹配| H[执行明确的下一步]
    G -->|冲突或关键信息缺失| I[说明缺口后再改]
```

## 保存与接手

```mermaid
sequenceDiagram
    actor User as 用户
    participant Source as 源会话
    participant CLI as Handoff CLI
    participant Local as 本机检查点
    participant Target as 目标新会话
    User->>Source: 保存交接
    Source->>CLI: draft
    CLI->>Local: 读当前任务和版本
    Source->>CLI: save 结构化更新
    CLI->>CLI: 检查版本、Git 状态与载荷预算
    CLI->>Local: 原子更新，不归档旧版本
    User->>CLI: continue codex / opencode
    CLI->>Target: 启动新会话并提供读取命令
    Target->>CLI: prompt --revision N
    CLI-->>Target: 短检查点和 Git 标记
    Target->>Target: 核对相关文件，继续或报告缺口
```

## 手动保存与验收

如果源工具不可用，在 Git 项目目录运行 `handoff.cmd draft`（用实际克隆路径调用），用返回的 `base` 制作一份 UTF-8 JSON，至少包含 `goal` 和 `next`（第一次保存或换任务时必填）。有不确定的内容就写进 `unknowns`，不要猜测已经通过的测试。示例：

```json
{
  "base": 0,
  "goal": "修复导出时的中文文件名",
  "progress": ["已加复现测试，未提交"],
  "verified": ["运行 export 测试，复现 Windows 上的失败"],
  "avoid": ["不改公共 API"],
  "references": ["tests/test_export.py::test_cjk_filename"],
  "unknowns": ["尚未在 Linux 验证"],
  "next": "检查导出路径的编码后，运行同一个复现测试"
}
```

1. `handoff.cmd save --file <UTF-8 JSON 文件>`；如果 `base` 已变化，先重新 `draft`。
2. `handoff.cmd prompt` 检查初始载荷，再 `continue codex` 或 `continue opencode`。
3. 用同一任务跑四个方向：Codex → OpenCode、OpenCode → Codex、Codex → 新 Codex、OpenCode → 新 OpenCode。有未提交文件时验证不会被覆盖；把一条硬约束用 `pin add` 固定，检查接手方是否遵守。验收看它能不能做对第一步，而不是是否复述了摘要。

如果切换 Git 分支或其他会话继续改了内容，`prompt` 会重新采样 Git 状态。匹配的 Git 状态不代表工作区内容完全一致。版本变化时启动指令不会悄悄改读新版本，重新审阅后再启动即可。

<a id="trae-capture"></a>

## Trae 检查点 → Codex 或 OpenCode

在 Trae 的当前对话里提炼任务目标、用户约束、证据与下一步。不必导出聊天历史，也不要把未经复验的旧测试结果当成当前结果。可以直接在 Trae 发这条消息：

```text
请为另一个 AI 写一份短任务检查点，只输出 JSON。goal 和 next 是两个必填的单行字符串。
如需补充，可用 progress、verified、avoid、unknowns、references，每项最多五条短字符串。
区分已验证与待验证。不要带 base、目录、聊天历史、凭据，也不要改文件。
```

最短可用示例：`{"goal":"核对导出文件名","next":"先运行导出测试","avoid":["不改公共 API"]}`。

复制 JSON，在 Trae 中打开要交接项目的终端，运行下面命令。将路径换成 megaworking 的实际克隆位置：

```powershell
& 'C:\path\to\mega-working\megaworking.cmd' capture trae --clipboard
```

在星图「本机」点击 Trae，把新卡片拖给 Codex 或 OpenCode。已打开列表时可重新检测。预览会显示命令运行时的目录，不要求 Git，也不采信 JSON 中的目录。确认后才会启动接收方。Trae 的接收仍是复制交接包，无法自动启动。

- Windows 可用 `--clipboard`，只在显式运行时读取当前剪贴板。所有平台也可用 `capture trae --file checkpoint.json` 或 UTF-8 标准输入。
- 本机状态目录保存 `trae-cards.sqlite3`，每个目录只有一份当前检查点，总共保留最近 20 个目录。用 `capture trae --clear` 移除当前目录的卡片。
- 这不是对 Trae 会话库的读取或迁移，不会把单个检查点当成多次重复任务的证据。旧版 Git 检查点入口 `save --source trae` 和 `continue codex` 仍可用，但与星图导入独立。
