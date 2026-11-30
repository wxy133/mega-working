import { spawn } from 'node:child_process';
import { resolve } from 'node:path';

export const Megaworking = async ({ worktree }) => ({
  'chat.message': async ({ sessionID, messageID }, { message, parts }) => {
    const canonical = path => process.platform === 'win32' ? resolve(path).toLowerCase() : resolve(path);
    if (!worktree || canonical(worktree) !== canonical(config.root) || message.role !== 'user') return;
    const prompt = parts.filter(part => part.type === 'text' && !part.synthetic && !part.ignored)
      .map(part => part.text).join('\n');
    if (!prompt || prompt.length > 180) return;
    await new Promise(resolve => {
      const child = spawn(config.python, [config.script, 'flows', 'observe', 'opencode', config.root, config.home],
        { cwd: config.root, stdio: ['pipe', 'ignore', 'ignore'], windowsHide: true, timeout: 6500 });
      child.on('error', resolve);
      child.on('close', resolve);
      child.stdin.on('error', () => {});
      child.stdin.end(JSON.stringify({ sessionID, messageID: messageID || message.id, prompt }));
    });
  },
});
