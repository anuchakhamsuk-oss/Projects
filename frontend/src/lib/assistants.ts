/** `argv` starts the MCP server; NAME stands for the assistant. `env` holds settings that differ from the defaults. */
export type Start = { argv: string[]; env: Record<string, string> }

const quote = (s: string) => (/[^\w@%+=:,./\\-]/.test(s) ? `"${s}"` : s)

/** The one command that registers Revenue OS in each assistant. '--' is quoted because PowerShell can swallow a bare one. */
export function startCommand(name: string, { argv, env }: Start): string {
  const run = argv.map((a) => quote(a === 'NAME' ? name : a)).join(' ')
  const vars = (flag: string) => Object.entries(env).map(([k, v]) => ` ${flag} ${quote(`${k}=${v}`)}`).join('')
  if (name === 'claude-code') return `claude mcp add --scope user revenue-os${vars('-e')} '--' ${run}`
  if (name === 'codex') return `codex mcp add revenue-os${vars('--env')} '--' ${run}`
  if (name === 'grok') return `grok mcp add${vars('-e')} revenue-os '--' ${run}`
  return run
}
