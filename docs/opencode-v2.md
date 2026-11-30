# OpenCode V2

OpenCode V1 仍默认从本机 SQLite 读取。V2 可以通过用户明确指定的本机服务，只读列出会话并准备短包。只显示该服务已有的本机会话，不导入其他实例的记录，也不合并 V1 历史。

OpenCode V1 still uses the local SQLite reader by default. Opt in to a local V2 server to list its sessions and prepare a handoff. The adapter does not import chats from other server instances or merge V1 history.

<a id="setup"></a>

## Windows PowerShell

1. 如果已经有 V2 服务，用其实际回环地址，不必另开。否则，从平时使用的 V2 环境启动服务；第一个 PowerShell 窗口只给这个进程设置密码。 / Reuse your existing local V2 server if you have one. Otherwise start it from your usual V2 environment in the first PowerShell window:

   ```powershell
   $env:OPENCODE_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'OpenCode local password' -AsSecureString)).Password
   opencode serve --hostname 127.0.0.1 --port 4096
   ```

2. 在第二个窗口输入同一个密码，启动 megaworking，点「本机」里的 OpenCode。 / In a second window, enter the same password, start megaworking, and select OpenCode on the Local map:

   ```powershell
   $env:MEGAWORKING_OPENCODE_V2_URL = 'http://127.0.0.1:4096'
   $env:MEGAWORKING_OPENCODE_V2_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Same password' -AsSecureString)).Password
   .\megaworking.cmd ui
   ```

如果 `PATH` 里的 `opencode` 还是 V1，可以在启动 megaworking **之前**指定本机 V2 可执行文件。 / If `opencode` on your `PATH` is still V1, set the local V2 executable before starting megaworking:

```powershell
$env:MEGAWORKING_OPENCODE_V2_EXE = 'C:\path\to\opencode.exe'
```

Only explicit `127.0.0.1` or `[::1]` URLs with a port are allowed. Do not expose the server to the network. The password is not shown in the map or included in launch arguments. It is passed only to the V2 process that connects to the same service. On macOS or Linux, use the same connection variables with `python3 handoff.py ui` and copy the packet. To return to V1, unset `MEGAWORKING_OPENCODE_V2_URL` and restart.

只允许明确的 `127.0.0.1` 或 `[::1]` 地址及端口，不要把服务暴露到局域网。密码不显示在星图或启动参数里，只传给连接指定服务的 V2 进程。取消 `MEGAWORKING_OPENCODE_V2_URL` 后重启即可恢复 V1。

## Limits / 限制

- Listing reads only session metadata. Preview reads up to 40 recent messages from the selected session, with a 1 MiB response limit and one retry at 12 messages for an oversized page. No pagination through the transcript, tool output in the packet, or summarization calls.
- 会话列表只读元数据。交接预览最多读选中会话的 40 条近期消息；单份响应上限 1 MiB，超限才以 12 条重试一次。不翻阅全量历史、不把工具输出放入交接包、不额外调用模型。
- Windows launch requires a verified V2 CLI. It opens a fresh session on the configured service, not the default OpenCode instance. If the CLI is incompatible or the service is unreachable, copy remains available. Review the short packet before launching: the V2 CLI receives it as a local `--prompt` argument.
- Windows 一键启动会校验 V2 CLI 版本，确认后在指定服务内开新会话。CLI 不兼容或服务不可达时，可以复制交接包。启动前请核对短包内容：V2 CLI 通过本机的 `--prompt` 参数接收它。见 [Windows 终端验收](acceptance.md#opencode-v2-windows)。
