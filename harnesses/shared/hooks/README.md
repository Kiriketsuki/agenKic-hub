# Slack posting guard

Install this hook in the provider profiles that T3 uses. Set `SLACK_BLOCKED_CHANNELS`
to a comma-separated list of restricted Slack channel IDs. The guard blocks message
posts, thread replies, schedules, draft creation, and file shares for those channels.
A send with a draft ID uses the same destination check. Reads, unshared uploads, and
writes to other channel IDs pass. When `SLACK_BLOCKED_CHANNELS` is unset or empty, the
guard fails open and exits 0. Set `SLACK_BLOCK_REASON` to customize the denial text,
using `{channel}` as a placeholder for the matched channel ID.

## Register on Linux and Windows

Use Python 3.9 or newer. Keep the script in a stable checkout or copy it to a
stable local directory. Run one command from that location to generate the
registration with absolute paths.

- Linux/macOS: `python3 slack-posting-guard.py --entry`
- Windows PowerShell: `py -3 .\slack-posting-guard.py --entry`

Merge the printed object into the `hooks.PreToolUse` array in the active
provider configuration. Create the array if absent. Preserve existing entries.
If an entry already invokes this script, replace it in place. Repeat runs
should leave one entry per provider profile.

| Provider | Configuration | Activation |
| --- | --- | --- |
| Codex | `$CODEX_HOME/hooks.json` or the default `~/.codex/hooks.json` | Restart the provider session and trust the entry in `/hooks`. |
| Claude Code | `$CLAUDE_CONFIG_DIR/settings.json` or the default `~/.claude/settings.json` | Restart the provider session and check `/hooks`. |

The path examples apply under the provider account's home on either OS.
Use a profile dedicated to T3 if the same provider also runs sessions outside T3.

## Check the installation

Set `SLACK_BLOCKED_CHANNELS=C0EXAMPLE01`. Run the command from the generated entry
with this JSON on stdin. Expect exit code 2 and a denial on stderr.

```json
{"tool_name":"mcp__codex_apps__slack_slack_send_message","tool_input":{"channel_id":"C0EXAMPLE01","thread_ts":"123.4"}}
```

Replace the channel with `C0ALLOWED02` and expect exit code 0. These checks
exercise the script without contacting Slack. For provider dispatch verification,
use an isolated T3 profile with a stub Slack MCP server. Give its send and read
tools the same names and argument shapes as the connector. Check that the stub
receives only the allowed calls. In Codex, check both direct and nested dispatch
when each is available. In the nested case, derive the destination in JavaScript
and check that the nested promise rejects before the stub receives the call.

## Enforcement boundary

Codex documents `PreToolUse` for direct MCP calls and for each dispatched call
inside code mode (`functions.exec`). The guard uses the nested tool's resolved
arguments. It does not inspect the JavaScript wrapper. Claude Code invokes
`PreToolUse` for direct MCP calls, including plugin-scoped tool names.
[Codex hooks](https://learn.chatgpt.com/docs/hooks)
[Claude Code hooks](https://code.claude.com/docs/en/hooks)

Enforcement requires a trusted, enabled hook and a provider that exposes the
Slack call to it. Browser actions, direct HTTP or CLI calls, tools with other
names, connector-internal dispatch, and previously scheduled deliveries fall
outside this guard. A wrapper-only runtime needs a guard at its connector
boundary. Local fixture tests verify the hook command contract. Validate actual
dispatch and hook activation on each T3 host before relying on the guard there.
