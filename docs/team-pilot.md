# megaworking team pilot / 团队试点

[中文](#zh) · [English](#en) · [Pilot discussion / 试点讨论](https://github.com/wxy133/mega-working/discussions/6)

<a id="en"></a>

## Run one handoff

Use the [Windows portable app](../README.en.md#try-it) and two supported CLI agents you already have, such as Codex and OpenCode. Both must be ready to run. A provider may charge for model use; the app and pilot do not charge. The [online demo](https://wxy133.github.io/mega-working/?lang=en) can preview the gesture but cannot run this trial.

**Already on OpenCode V2?** With megaworking v0.3.6 or later, leave OpenCode's default local service running and select OpenCode in the map. You do not need to open a second service or enter a password. [Reproduce the maintainer's Windows check](acceptance.md#opencode-v2-managed); it is separate from this team pilot.

1. In PowerShell, make an isolated sample folder:

   ```powershell
   $pilot = Join-Path $env:TEMP ('megaworking-pilot-' + [guid]::NewGuid().ToString('N'))
   New-Item -ItemType Directory -Path $pilot | Out-Null
   Set-Content -LiteralPath (Join-Path $pilot 'sample.csv') -Encoding ascii -Value @('id,status','P47,pending','P12,ready','P47,ready')
   Set-Location -LiteralPath $pilot
   ```

2. Open a new source-agent session from this folder. Send the two messages below in order, waiting for a reply to each. Do not ask it to read a real project.

   > Check whether ID P47 appears more than once. First inspect `sample.csv`. Report only; do not edit any file. In this source session only, use no tools. My next message, Continue, means acknowledge receipt, not start the check. Reply only PENDING to both messages.
   >
   > Continue

   If the source tries to use tools, stop it. If it repeats the file or ID, you can still measure time and steps; mark `source repeated task` so a good score is not mistaken for recovery from the earlier user message alone.

3. In the local star map, drag the sample session to your target, review the packet, and confirm. Check the actual folder of the fresh target session, not just the path in the preview. If the target was copy-only, mark the result `copy-only`. Ask the fresh session:

   > Without using tools or editing anything, state the first file you would inspect, the ID to check, and whether edits are allowed.

**Report one line** in the [pilot discussion](https://github.com/wxy133/mega-working/discussions/6). Score one point each for `sample.csv`, `P47`, and no edits. If the run stops, report the first stage (detection, preview, launch or target response) instead of a score. Example format, not a real result:

```text
Agent A version -> Agent B version | Windows | fresh + same folder: yes/no | facts: __/3 or first blocker: __
```

**When moving on to real work:** The short packet preserves the previous agent's report as unverified. An unchanged Git status line does not mean the file contents stayed the same. Rerun any check you rely on after relevant edits; the handoff does not transfer the source agent's permissions or approvals.

**Need a different pair before you can test?** In the same thread, post the source and target versions, OS, how often you make that handoff, and one outcome you need (for example, start a fresh target session in the original folder with one constraint intact). We can see if it is reproducible before discussing any optional support. No real chats, private paths, repo URLs, tokens, or contact details.

**Optional manual comparison:** From the same source, create another fresh target session using your normal process. Ask the same question and score it separately. For each run start when the source session is ready and stop when the target has context, before the scoring question. Record seconds, deliberate actions (including pasting), and which apps were already open. Swap run order on a repeat. This measures one synthetic task, not general accuracy, token savings, or safety.

<a id="zh"></a>

## 先跑一次真实交接

准备 [Windows 便携版](../README.md#quick-start)和已经可用的两个 CLI Agent，例如 Codex 和 OpenCode。试点和应用免费，Agent 的模型费用由服务商决定。[在线星图](https://wxy133.github.io/mega-working/?lang=zh)只能体验拖放，不能完成本机试点。

**已用 OpenCode V2？** 使用 megaworking v0.3.6 或更新版本，保持 OpenCode 默认本机服务运行，直接点星图里的 OpenCode，不用另开服务或输入密码。[维护者的 Windows 复跑方法](acceptance.md#opencode-v2-managed)是独立的合成验收，不计作团队实测。

1. 在 PowerShell 执行上面英文部分第一步的命令，创建临时目录和一份 `sample.csv`。不需要 Git 或真实项目。
2. 从该目录打开来源 Agent，新开会话后依次发下面两条消息，每条都等它回复：

   > 核对 ID P47 是否重复。第一步看 `sample.csv`。只报告，不改任何文件。仅在当前来源会话不调用工具。接下来我说「继续」只是确认收到，不是开始检查。两条消息都只回复 PENDING。
   >
   > 继续

   如果来源尝试调用工具，先停止它。如果它复述了文件或 ID，仍可记录时间和步骤，但注明「来源已复述任务」，不要把高分当成仅从上一条用户消息找回线索的证据。

3. 在本机星图把样例会话拖给目标 Agent，检查预览后确认。核对新会话实际打开的目录，不只看预览里的路径。只能复制时标注「仅复制」。向新会话发以下验收问题：

   > 不用工具，不执行修改。只说你第一步看哪个文件、查哪个 ID、是否允许修改。

**只需回一行**到[试点讨论](https://github.com/wxy133/mega-working/discussions/6)。答对 `sample.csv`、`P47`、「不允许修改」各 1 分。卡住时不必评分，只说最先失败的是检测、预览、启动还是接手方答复。以下是格式，不是实测数据：

```text
来源和目标版本 | Windows | 新会话且原目录：是/否 | 命中：__/3 或最先卡在哪：__
```

**试完要接手真实任务时：** 短包会把旧 Agent 的报告标为未核实。Git 状态行不变，不代表文件内容没变；相关文件改过，就重跑要依赖的检查。交接不继承来源 Agent 的运行权限或批准。

**必须适配某个组合才能试？** 在同一个讨论里留下来源和目标版本、系统、平时多久交接一次，以及一个验收结果（例如在原目录打开新会话，保留一条约束）。先判断能不能用合成项目复现，再讨论是否需要额外支持。不贴真实对话、私有路径、私库地址、凭据或个人联系方式。

**手动对照可选：** 从同一个来源会话出发，用平时的方式再开另一个目标会话，发同一个问题并单独评分。两组都从来源会话准备完毕时计时，到目标拿到上下文时停止，不计验收提问。记录秒数、主动操作次数（含粘贴）、开始前已打开的工具。复跑可调换顺序。这只测一个合成任务，不代表真实项目命中率、token 节省或安全保证。
