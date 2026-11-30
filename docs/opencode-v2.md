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

Only explicit `127.0.0.1` or `[::1]` URLs with a port are allowed. Do not expose the V2 server to the network. The password stays with the megaworking process and is neither shown in the map nor passed to target CLIs. On macOS or Linux, use the same environment variables with `python3 handoff.py ui`. To return to V1, unset `MEGAWORKING_OPENCODE_V2_URL` and restart megaworking.

只允许明确的 `127.0.0.1` 或 `[::1]` 地址及端口，不要把 V2 服务暴露到局域网。密码不显示在星图里，也不会传给目标 CLI。取消 `MEGAWORKING_OPENCODE_V2_URL` 后重启 megaworking 即恢复 V1 路径。

## Limits / 限制

- Listing reads only session metadata. Preview reads up to 40 recent messages from the selected session, with a 1 MiB response limit and one retry at 12 messages for an oversized page. No pagination through the transcript, tool output in the packet, or summarization calls.
- 会话列表只读元数据。交接预览最多读选中会话的 40 条近期消息；单份响应上限 1 MiB，超限才以 12 条重试一次。不翻阅全量历史、不把工具输出放入交接包、不额外调用模型。
- In V2 mode, OpenCode is a copy-only target on the map, so a handoff cannot accidentally launch an unrelated OpenCode instance. For CLI-to-CLI evidence, see the [OpenCode 2.4.3 check](acceptance.md#opencode-v2-round-trip).
- 启用 V2 后，星图向 OpenCode 交接时使用复制，不会误启动另一个实例。见 [真实 CLI 验收](acceptance.md#opencode-v2-round-trip)。
