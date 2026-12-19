# Setting up a Grok Bot Chief of Staff

A Grok Build Cloud Automation can act as your chief of staff (`<bot-name>`) above T3 Code project threads. You chat with `<bot-name>` from Slack, mobile, or desktop, while `<bot-name>` reads thread state over T3 Remote MCP and wakes on authenticated webhook alerts.

## Architecture overview

`<bot-name>` sits between you and your project `Owner` threads. It holds no project scope and writes no repository code.

```text
You (Slack / Mobile / Desktop)
   ^
   |  chat, approvals, schedules
   v
Grok Build Cloud Automation (<bot-name>)
   |                                 ^
   |  T3 Remote MCP (/mcp)           |  Authenticated Webhook
   |  read status, launch, organize  |  question, BROKEN:, requested_ping
   v                                 |
T3 Code Host (<host>) ---------------+
   `-- Owner -> Orch -> Build / Fix / Review
```

Two paths keep the bot reactive without polling in a loop:

- **Control path (`T3 Remote MCP`)**: `<bot-name>` calls `https://<address>/mcp` to list projects, read coordinator status lines, launch `Owner` threads, and pin or snooze threads.
- **Alert path (`Authenticated Webhook`)**: Running T3 threads call the automation webhook only when they need your decision, hit a blocking failure, or reach an explicit ping request.

## Step 1: Expose T3 Code over Remote MCP

Expose your T3 Code host so external CLI tools and cloud automations can reach `https://<address>/mcp` over T3 Connect or Tailscale HTTPS.

### Pair from the UI or headless CLI

- **Desktop or web UI**: Press `Cmd/Ctrl+K` and run `"Use T3 Code in another app (MCP)"`, or open **Settings > Sharing & access**.
- **Headless CLI**: Issue a one-time pairing token on the T3 host:

```bash
t3 auth pairing create --label <bot-name>-mcp --ttl 1h
```

Pass `--scope orchestration:read` when you want a read-only token during initial testing. Review or revoke active clients later under **Settings > Sharing & access > Authorized clients**, or run `t3 auth session list`.

### Register T3 Code in local CLI tools

Verify remote MCP access from Claude Code or Codex CLI before wiring the cloud bot:

```bash
claude mcp add --transport http t3 https://<address>/mcp
codex mcp add t3 --url https://<address>/mcp
```

Complete the pairing or OAuth step when the client prompts you.

### Choose a permission tier

| Tier | Capabilities granted | When to use |
|:---|:---|:---|
| **Read Only** | List projects, read thread runs, and inspect status lines (`orchestration:read`) | First connection, prompt testing, and read-only audits |
| **Supervised** | Inspect state and pause for confirmation before mutating threads or workspaces | Early interactive delegation before unattended orchestration |
| **Full Access** | Launch, message, snooze, and settle threads across linked environments | Proven `<bot-name>` automations with strict steering and alert rules |

Start with **Read Only** access until your bot prompt and webhook flow behave as expected, then grant **Full Access**.

## Step 2: Configure the Grok Build Cloud Automation

Create the `<bot-name>` automation in the Grok Build (Cursor) cloud automations dashboard.

### Configure triggers and MCP access

1. **Webhook trigger**: Enable the webhook endpoint `https://api2.cursor.sh/automations/webhook/<automation-id>` and require `Authorization: Bearer <secret>`. Save both `<automation-id>` and the bearer secret in a password manager.
2. **Slack trigger (optional)**: Add a mention or DM trigger so you can ask for status summaries, request new `Owner` threads, or answer `NEEDS YOU:` prompts from Slack.
3. **Schedule trigger (optional)**: Add a periodic sweep to pin active `Owner` threads, snooze idle long-lived owners, and archive settled clutter.
4. **Remote MCP server**: Attach `https://<address>/mcp` in the automation's MCP configuration using your paired T3 credentials.

### Define the bot rules

Put these rules into `<bot-name>`'s automation instructions:

- **Hierarchy**: Follow `You -> <bot-name> -> Owner -> Orch -> Role` (`Build`, `Fix`, `Test`, `Review`, `Diagnose`, `Plan`, `Research`, `Ops`, `Scratch`). Keep one `Owner: <project>` per project inside that project's T3 workspace.
- **Never write code directly**: `<bot-name>` never edits repository files or debugs code itself. It builds an opening brief with `t3-seed-prompt` and dispatches an `Owner` thread, which launches `Orch` and role threads through `t3_thread_launch`.
- **Status-line contract**: Every `Owner` and `Orch` thread ends each turn with `WAITING ON: <workstream slugs>`, `DONE`, or `NEEDS YOU: <decision>` (or `NEEDS YOU: nothing`). Treat `WAITING ON:` as active even when T3 Code shows the coordinator turn as finished, because child threads under it still run.
- **Steer only on direction or eligible alerts**: `<bot-name>` names, pins, snoozes, settles owners, and relays your decisions. It never steers, nudges, or answers project threads on its own without your instruction or an eligible webhook alert.

## Step 3: Wire the thread-to-bot alert webhook helper

This repository ships a reference Node.js 18+ webhook helper at `skills/ops/t3-thread-naming/bossi-hook.mjs`. That script reads `BOT_HOOK_URL` and `BOT_HOOK_SECRET` (or `BOSSI_HOOK_URL` and `BOSSI_HOOK_SECRET`) from environment variables. Copy and adapt that script for `<bot-name>` so threads send concise alerts without polling.

### Helper script (`bot-hook.mjs`)

```javascript
const webhookUrl =
  process.env.BOT_HOOK_URL ||
  process.env.BOSSI_HOOK_URL;
const timeoutMs = 3000;
const kinds = ['done', 'question', 'requested_ping'];

async function main(args) {
  const dryRun = args.at(-1) === '--dry-run';
  const fields = dryRun ? args.slice(0, -1) : args;
  const secret = process.env.BOT_HOOK_SECRET || process.env.BOSSI_HOOK_SECRET;
  if (!dryRun && (!webhookUrl || !secret)) {
    console.log('BOT_HOOK_URL or BOT_HOOK_SECRET not set');
    return;
  }

  const [kind, title, threadId, environmentId, summary] = fields;
  if (
    fields.length !== 5 ||
    !kinds.includes(kind) ||
    fields.some((value) => !value.trim())
  ) {
    console.error(
      `Usage: node bot-hook.mjs <${kinds.join('|')}> <title> <threadId> <environmentId> <summary> [--dry-run]`,
    );
    process.exitCode = 2;
    return;
  }

  const body = JSON.stringify({ kind, title, threadId, environmentId, summary });
  if (dryRun) {
    console.log(body);
    return;
  }

  let failure = 'unknown error';
  for (let attempt = 0; attempt < 2; attempt++) {
    let response;
    try {
      response = await fetch(webhookUrl, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${secret}`,
          'Content-Type': 'application/json',
        },
        body,
        redirect: 'manual',
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch (error) {
      const name = error?.name || 'Error';
      const code = error?.cause?.code ?? error?.code;
      failure = code ? `${name} (${code})` : name;
      const transient =
        error?.name === 'TimeoutError' ||
        error?.cause?.code?.startsWith('E') ||
        ['UND_ERR_CONNECT_TIMEOUT', 'UND_ERR_SOCKET'].includes(error?.cause?.code);
      if (transient && attempt === 0) continue;
      break;
    }

    await response.body?.cancel().catch(() => {});
    if (response.ok) return;
    failure = `HTTP ${response.status}`;
    if (
      response.status !== 408 &&
      response.status !== 429 &&
      response.status < 500
    ) {
      break;
    }
  }

  throw new Error(`Bot webhook delivery failed: ${failure}`);
}

await main(process.argv.slice(2));
```

Key design guarantees in this helper:

- **Portable Node.js 18+ runtime**: Uses native `fetch` and `AbortSignal.timeout` with zero external packages.
- **3-second timeout and 1 transient retry**: Retries once on `TimeoutError`, socket errors, `HTTP 408`, `HTTP 429`, or `5xx` responses, and fails fast on other `4xx` status codes.
- **Manual redirects (`redirect: 'manual'`)**: Blocks HTTP redirects so another server never receives your `Authorization: Bearer` header.
- **Fail-open when unset**: Exits cleanly when `BOT_HOOK_URL` or `BOT_HOOK_SECRET` (or `BOSSI_HOOK_URL` / `BOSSI_HOOK_SECRET`) is missing, so threads without webhook access keep running.
- **5-field JSON payload and `--dry-run`**: Validates `{ kind, title, threadId, environmentId, summary }` and prints the payload offline with `--dry-run`.

### Test offline and enforce anti-spam rules

Verify the helper offline before configuring live secrets:

```bash
node bot-hook.mjs question \
  "Owner: example-app" \
  "<thread-id>" \
  "<environment-id>" \
  "Confirm release target before tagging." \
  --dry-run
```

Enforce strict anti-spam rules across every thread prompt:

- Send `question` **once** per new question or `NEEDS YOU:` decision that you must answer, with the exact question in `summary`.
- Send `question` with `summary` starting with `BROKEN:` when a failure blocks the thread.
- Send `requested_ping` **once** when you or `<bot-name>` explicitly asked for a completion ping.
- Never send `done` for a plain finish, never repeat alerts, and never send progress updates. Coordinator status lines and child-to-parent reports handle routine completion.

## Step 4: Wire multi-machine environments

Link secondary T3 Code hosts so `<bot-name>` and `Owner` threads can target the machine that owns each repository or GUI session:

```bash
t3 environment link https://<secondary-host> --pairing-code <pairing-code>
t3 environment list
```

`t3 environment list` confirms each linked machine responds and prints the `<environment-id>` that threads pass in webhook payloads.

Install all three ops skill components so every provider shares identical orchestration rules:

| Component | Target harness | Shared skills included |
|:---|:---|:---|
| `skills-ops` | Claude Code (`~/.claude/skills/`) and Grok Build (auto-discovered) | `t3-thread-naming`, `t3-seed-prompt`, `circle-rule` |
| `skills-ops-codex` | Codex CLI (`~/.agents/skills/`) | `t3-thread-naming`, `t3-seed-prompt`, `circle-rule` |
| `skills-ops-agy` | Antigravity (`~/.gemini/config/skills/`) | `t3-thread-naming`, `t3-seed-prompt`, `circle-rule` |

All providers share one source for `t3-thread-naming`, `t3-seed-prompt`, and `circle-rule`. Every `Owner`, `Orch`, and worker thread applies identical status lines, webhook gates, and 3-round or 6-spoke loop limits.

## Security hygiene checklist

- Store `BOT_HOOK_URL`, `BOT_HOOK_SECRET`, and provider keys in `~/.t3/service.env` or host environment variables with `chmod 600 ~/.t3/service.env`, then run `t3 service restart`.
- Never print, log, or commit bearer secrets, pairing tokens, or `BOT_HOOK_SECRET` in repositories, transcripts, or `answers.yml`.
- Start Remote MCP access in **Read Only** mode while testing `<bot-name>`, and grant **Full Access** only after verifying prompt discipline and alert rules.
- Keep private webhook UUIDs (`<automation-id>`), `environmentId` values, tailnet FQDNs, machine hostnames, and internal workspace or channel names out of public repositories.
- Keep `redirect: 'manual'` on outbound webhook calls and keep `--lan` off on shared networks or tailnets.
- Audit **Settings > Sharing & access > Authorized clients** periodically and revoke unused sessions with `t3 auth session revoke`.

## Related guides

- [Setting up T3 Code](t3-code-setup.md)
- [Connecting Grok Build](connecting-grok.md)
