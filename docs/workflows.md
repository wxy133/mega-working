# megaworking 交接流程

## 星图：原目录，新会话

```mermaid
flowchart LR
    A[选择本机会话] --> B[拖向目标工具或同一工具]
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

## Trae → Codex

在 Trae 的当前对话里提炼任务目标、用户约束、证据与下一步。不必导出聊天历史，也不要把未经复验的旧测试结果当成当前结果。可以直接在 Trae 发这条消息：

```text
请为另一个 AI 写一份短任务检查点：只输出 JSON 草稿，包含 goal、progress、
verified、avoid、unknowns、references 和 next。区分已验证与待验证，不要改文件，
不要包含日志、凭据或内部地址。references 只写必要的文件或测试名。
```

在同一 Git 项目中用 `draft` 查当前 `base`，补进草稿，再保存，来源选 `trae`：

```powershell
& 'C:\path\to\mega-working\handoff.cmd' draft
& 'C:\path\to\mega-working\handoff.cmd' save --source trae --file draft.json
& 'C:\path\to\mega-working\handoff.cmd' continue codex
```

`draft.json` 是手动填写的短检查点，不是对话导出。Trae 目前是来源标记，不会自动读取其历史，也不能作为 `continue` 的目标。
