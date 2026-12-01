# megaworking team pilot / 团队试点

[中文](#zh) · [English](#en) · [Pilot discussion / 试点讨论](https://github.com/wxy133/mega-working/discussions/6)

<a id="en"></a>

## One task, two handoffs

Use the [Windows portable app](../README.en.md#try-it) and two supported CLI agents you already have, such as Codex and OpenCode. Both must be ready to run. A provider may charge for model use; the app and pilot do not charge. The [online demo](https://wxy133.github.io/mega-working/?lang=en) can preview the gesture but cannot run this trial.

**Already on OpenCode V2?** With megaworking v0.3.6 or later, leave OpenCode's default local service running and select OpenCode in the map. You do not need to open a second service or enter a password. [Reproduce the maintainer's Windows check](acceptance.md#opencode-v2-managed); it is separate from this team pilot.

**Only time for one handoff?** Run steps 1, 2 and 4. In the [pilot discussion](https://github.com/wxy133/mega-working/discussions/6), report the two CLI versions and whether a fresh target session opened in the original folder with the expected next step. If it failed, tell us the first step that failed. Skip the manual comparison and mark the result `single run`.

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

3. **Manual run:** Starting from the same source chat, hand off as you normally would. Stop the timer when a fresh target session has the context. No full transcript is necessary or requested. Then ask the target the question below.
4. **Star map run:** Start the timer in the open local star map. Drag the sample session to the same target, check the preview and confirm. Stop the timer when a different fresh target session has the context. Ask exactly the same question. Check the actual target working folder, not just the path written in the preview. If the tool is copy-only, label the result `copy-only` and include the paste step.

   > Without using tools or editing anything, state the first file you would inspect, the ID to check, and whether edits are allowed.

**Score:** one point each for `sample.csv`, `P47`, and no edits, out of 3. Separately record whether the target was a fresh session in the original folder. Count only deliberate actions (opening the target, typing or pasting a summary, dropping, confirming) between start and stop. Note whether each app was already open. This measures one synthetic handoff and the proposed first action, not real-task accuracy, token savings, or safety. On a repeat, switch the order of the two runs to see whether familiarity affected the timings.

**Report one line** in the [pilot discussion](https://github.com/wxy133/mega-working/discussions/6). Include agent versions and nothing from your real context. Example format, not a real result:

```text
Agent A version -> Agent B version | Windows | manual: __ s / __ steps / __ of 3 | map: __ s / __ steps / __ of 3 | fresh + same folder: yes/no | one remaining pain: __
```

If something failed, note whether it was missing from the preview, failed to launch, or was present but ignored by the target. You can also say if a particular integration or onboarding result would be worth paying for. No real chats, private paths, repo URLs, tokens, or contact details.

<a id="zh"></a>

## 同一任务，两种交接

准备 [Windows 便携版](../README.md#quick-start)和已经可用的两个 CLI Agent，例如 Codex 和 OpenCode。试点和应用免费，Agent 的模型费用由服务商决定。[在线星图](https://wxy133.github.io/mega-working/?lang=zh)只能体验拖放，不能完成本机试点。

**已用 OpenCode V2？** 使用 megaworking v0.3.6 或更新版本，保持 OpenCode 默认本机服务运行，直接点星图里的 OpenCode，不用另开服务或输入密码。[维护者的 Windows 复跑方法](acceptance.md#opencode-v2-managed)是独立的合成验收，不计作团队实测。

**只有时间试一次？** 做第 1、2、4 步即可。到[试点讨论](https://github.com/wxy133/mega-working/discussions/6)留下两个 CLI 的版本、新会话是否在原目录打开、是否拿到了预期的下一步。失败时只说最先卡在哪一步。不必做手动组，标记「单次试用」。

1. 在 PowerShell 执行上面英文部分第一步的命令，创建临时目录和一份 `sample.csv`。不需要 Git 或真实项目。
2. 从该目录打开来源 Agent，新开会话后依次发下面两条消息，每条都等它回复：

   > 核对 ID P47 是否重复。第一步看 `sample.csv`。只报告，不改任何文件。仅在当前来源会话不调用工具。接下来我说「继续」只是确认收到，不是开始检查。两条消息都只回复 PENDING。
   >
   > 继续

   如果来源尝试调用工具，先停止它。如果它复述了文件或 ID，仍可记录时间和步骤，但注明「来源已复述任务」，不要把高分当成仅从上一条用户消息找回线索的证据。

3. **手动组：** 从这段来源会话开始，按你平时的方式把任务交给目标 Agent，不必搬整段历史。新的目标会话拿到上下文时停止计时。然后发下面的验收问题。
4. **星图组：** 从已经打开的本机星图计时，把同一张会话卡拖给同一个目标，检查预览后确认。另一个全新的目标会话拿到上下文时停止计时。发同一条验收问题。核对目标实际打开的目录，不只看预览里的路径。只能复制时，标注「仅复制」并把粘贴计入步骤。

   > 不用工具，不执行修改。只说你第一步看哪个文件、查哪个 ID、是否允许修改。

**怎么评分：** 答对 `sample.csv`、`P47`、「不允许修改」各 1 分，共 3 分。另外记录是否新开会话、原目录是否保留。只数计时范围内要用户主动做的步骤，例如启动、写摘要、粘贴、拖动、确认；注明测试开始时哪些工具已打开。复跑时可调换两组顺序，检查熟练度是否影响结果。单次只测这条合成任务和拟做的第一步，不代表真实项目命中率或 token 节省。

**只需回一行**到[试点讨论](https://github.com/wxy133/mega-working/discussions/6)。以下是格式，不是实测数据：

```text
来源和目标版本 | Windows | 手动：__ 秒 / __ 步 / __ 分 | 星图：__ 秒 / __ 步 / __ 分 | 新会话且原目录：是/否 | 还卡在哪：__
```

失败时标明是「预览缺失」「启动失败」还是「接手方看到了但没遵守」。也可以说一项值得为之付费的适配或上手服务结果。不贴真实对话、私有路径、私库地址、凭据或个人联系方式。
