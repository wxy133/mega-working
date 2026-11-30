# Contributing / 参与贡献

欢迎用中文或英文提交 Issue 和 PR。项目最关心三个问题：能不能识别原目录、交接包够不够短、接手方能不能做对第一步。

## 提交修改

1. Fork [wxy133/mega-working](https://github.com/wxy133/mega-working)，克隆自己的 Fork，再用 `git switch -c feat/my-change` 创建分支。
2. 在仓库根运行 `python -m unittest discover -s tests -v`。要检查界面，运行 `python handoff.py ui`，使用「演示」数据尝试拖拽、取消和确认。
3. 推送到你的 Fork，向上游 `main` 开 Pull Request。写清改动、测试方法、以及哪些工具实测过。仓库不需要给外部贡献者主分支写权限。

## 从哪里开始

| 方向 | 入口 | 推荐验证 |
| --- | --- | --- |
| 增加接收目标 | [`agent_tools.py`](agent_tools.py) | 官方交互式启动参数、缺失时复制、工作目录不来自客户端 |
| 增加来源 | [`agent_sessions.py`](agent_sessions.py) | 合成会话夹具、真实目录识别、读量与交接包上限 |
| 星图交互 | [`web/galaxy.js`](web/galaxy.js) 和 [`web/galaxy.css`](web/galaxy.css) | 检查拖放、确认、取消、减弱动态效果 |
| 效果和兼容性 | [`docs/acceptance.md`](docs/acceptance.md) | 分开记录字节、token、预设事实与下一步命中 |

Windows 便携包只包含显式列出的文件和固定版本的 CPython。维护者可用 `python scripts/package_windows.py output/megaworking-windows-x64.zip` 构建，再用 `python scripts/smoke_portable.py output/megaworking-windows-x64.zip` 验证。构建脚本会验证上游运行时 SHA-256 并打印产物的 SHA-256。Windows CI 运行同一套命令。

新增适配器应明确区分「可读来源」「可启动接收」和「仅复制」。不读取凭据、不复制完整会话、不把交接文本拼进 shell 命令；执行前保留用户确认。请只使用合成或脱敏证据，不上传私有路径、对话、账号信息或未公开代码。

## Report a Compatibility Check / 提交兼容性实测

无需提交代码。在[现有兼容性验证讨论](https://github.com/wxy133/mega-working/issues/1)贴上系统、两个 CLI 的版本、交接方向、是否保留目录及是否新开会话。能测 token 时注明接收侧的原始字段；只测了复制或启动也欢迎注明。可从[验收脚本](docs/acceptance.md)复跑现有案例，不要上传真实对话。

No code is required. Add the OS, CLI versions, direction, and pass/fail for the original folder and fresh session to the [existing compatibility issue](https://github.com/wxy133/mega-working/issues/1). Mark copy-only and launch-only checks as such. Report receiver token fields only when measured, and share no real chat logs.

**English:** Fork the repository, open a branch, and run `python -m unittest discover -s tests -v` before opening a PR. Include the OS and agent version, what was tested, and what remains unverified. Use synthetic fixtures rather than real chat logs.
