---
name: kifune
description: >-
  Use when heavy work should leave the laptop: a full test suite, a race run, a
  large build, or any job the heavy-job governor would gate. kifune starts a
  throwaway boat.dev sandbox, links it to T3 Code as an environment, and
  deletes it when the work stops. Also covers kifune setup, doctor, the CLI,
  and cleanup. Triggers: "kifune", "/kifune", "boat sandbox", "offload this",
  "run the tests on boat", "run it remote", "boat_up", "set up kifune".
---

# kifune

kifune runs one heavy job on a short-lived boat.dev sandbox. The sandbox links
to T3 Code, so a delegated T3 thread runs there and the laptop keeps its RAM.
Repo: https://github.com/Kiriketsuki/kifune.

This skill works in Claude Code, Codex and Antigravity (agy). The flow needs the
T3 Code orchestration tools (`delegate_task`), so run it from a T3 Code thread.
Outside T3 Code, use the CLI and `kifune exec` instead.

## When to offload

Offload when all three are true:

1. The repo owner is in the kifune `allowed_owners` list. The default is the
   user's own GitHub login. An owner in `explicit_owners` also passes, but
   only with an explicit request. kifune refuses every other owner.
2. The job is heavy: a full test suite, a race run, a large build, or a
   `docker build`. These are the jobs that the local heavy-job governor
   (`heavy.sh`) would gate.
3. The code can leave the machine. An employer repo or employer code
   leaves the machine only when the user's current message asks for it
   explicitly. See "Explicit owners" below.

Do not offload a quick check, a single test file, or a lint run. A sandbox
takes about 20 s to link, so a short job runs faster on the laptop under the
governor.

## The flow

1. Push the branch. The sandbox clones from GitHub, not from the local disk.
   Uncommitted work does not reach it.
2. Call the kifune MCP tool `boat_up` with `repo` (`owner/name` or a GitHub
   URL) and `ref` (a branch or a tag, default the default branch). Also pass
   `job`: the command that you will run, such as `cargo test --workspace`. It
   returns `{sandboxId, environmentId, projectId, projectPath, url}`.
3. Call the T3 Code tool `delegate_task` with `target.environmentId` and
   `target.projectId` from that reply. Put the exact command in the task, for
   example `Run cargo test --workspace and report the failures verbatim.`
4. Read the result. Report failures with the verbatim output.
5. Call `boat_down` with the `sandbox_id` as soon as the delegated task
   returns and you need no rerun. Do not wait until you finish your
   report. An idle sandbox
   still costs money. Also pass `outcome`: `pass` when the job passed,
   `fail` when it failed, or `cancel` when you stopped it.

Call `delegate_task` right after `boat_up`. The reaper deletes a sandbox
that gets no thread and no `boat_exec` call within `idle_minutes` (default
10) after `boat_up` returns. If you wait longer, call `boat_up` again.

Run one job per sandbox. For a second unrelated job, call `boat_up` again.

### Job and outcome

kifune records `job` and `outcome` in its stats log. It sorts the job into
test, build, lint, bench or other. It also picks a label from a fixed list
of programs and subcommands, such as `cargo test` or `npm run`. A job with
no known program gets `other`. kifune never stores the job text and never
copies a word from it.

- Put the command alone in `job`. Do not put env values, tokens or passwords
  in it.
- Prefer the MCP `job` input to `kifune up --job`. A CLI argument shows in
  `ps` and in the shell history.
- Pass `job` and `outcome` only when the tool lists them. kifune v0.2.1 and
  earlier do not have them. Their server ignores an extra argument, so it
  never records the value. A strict client that reads `additionalProperties: false`
  in the tool schema refuses the call.
- A sandbox that the reaper deletes gets no outcome.

## Explicit owners

An owner in the kifune `explicit_owners` config, such as an employer org,
needs an explicit request each time.

- Offload that owner's repo only when the user's current message asks for
  it. A request from an earlier message does not count.
- Pass the user's own words from the current message as `explicit_reason`
  in `boat_up`, or as `kifune up --explicit "<request>"`. Never infer a
  reason, and never reuse a reason from an earlier request.
- Without a reason, kifune refuses the repo with exit code 2.
- The repo also needs a live approval grant. The user makes one at their
  own terminal with `kifune approve <owner/repo> [--ttl 30m]` and types the
  repo name to confirm. A grant covers one repo, allows many runs, and
  expires after 30 minutes by default, at most 8 hours.
- Without a live grant, `boat_up` and `kifune up` refuse and say so. Then
  ask the user to run `kifune approve <owner/repo>`. Never run it yourself,
  and never write the grants file.
- On Windows, `kifune approve` needs PowerShell or Windows Terminal. It
  refuses in Git Bash (mintty), because that terminal is not a Windows
  console. It also refuses when stdin is a pipe.
- A grant gates only the start of a sandbox. A sandbox that started under
  a grant keeps working after the grant expires.
- kifune writes each use to the event log `events.jsonl` before it creates
  the sandbox, with the reason and the grant id. The user audits those
  lines.
- kifune clones with the token of the entry's `github_user`. `gh` sign-in
  stays off for these owners, whatever `gh_signin` says. So agents on the
  sandbox cannot push to that owner.

To add an entry, the user edits the kifune config:

```json
"explicit_owners": [{"owner": "example-org", "github_user": "example-user"}]
```

For one run, `--config-set explicit_owners=example-org:example-user` or the
`KIFUNE_EXPLICIT_OWNERS` variable also works. A comma separates two entries.
An owner cannot be in both `allowed_owners` and `explicit_owners`. Run
`kifune doctor` to check that `gh` holds a token for each `github_user`.

## MCP tools

| Tool | Input | Use |
|---|---|---|
| `boat_up` | `repo`, optional `ref`, optional `explicit_reason`, optional `job` | Start and link a sandbox. `explicit_reason` is for an owner in `explicit_owners`. `job` is the command to run |
| `boat_list` | none | Show sandboxes with state, age, idle time and cost |
| `boat_exec` | `sandbox_id`, `command`, optional `timeout_seconds` (default 120, max 600) | Run one shell command in the repo directory, for debugging |
| `boat_down` | `sandbox_id`, or `"all"`, optional `outcome` | Unlink and delete at once. `outcome` is `pass`, `fail` or `cancel` |

Each provider shows these tools under its own MCP prefix. In Claude Code the
name is `mcp__kifune__boat_up`. In Codex and agy, find the tools by the server
name `kifune`.

If the MCP tools are absent, the same steps work from a shell:

```sh
kifune up --repo owner/name --ref feature/1-faster-tests
kifune list
kifune exec bx_... -- cargo test
kifune down bx_...
kifune down all
kifune up --repo example-org/name --explicit "<the user's words>"
```

kifune v0.3.0 and later also take `--job` and `--outcome`. Run
`kifune --help` first. If the help does not list them, leave them out.

```sh
kifune up --repo owner/name --job "cargo test"
kifune down bx_... --outcome pass
```

## Setup

If `boat_up` or `kifune up` says to run `kifune init`, the machine is not set
up. Do not run `init` for the user. It asks for a boat key and asks the user
to accept risky defaults. Tell the user to do these steps:

1. Install kifune with the command for the OS, from the block below.
2. Run `kifune init`. It sets the boat key, GitHub and T3. It adds the MCP
   entry `kifune mcp` for Claude Code and Codex when each is on `PATH`.
3. For agy, `init` adds no MCP entry. Add a stdio server named `kifune` that
   runs `kifune mcp` to the agy MCP config, or use the CLI.
4. Run `kifune doctor`.
5. Start a new agent session, so that it loads the kifune MCP server.

```sh
# Linux and macOS
curl --proto '=https' --tlsv1.2 -LsSf https://github.com/Kiriketsuki/kifune/releases/latest/download/kifune-installer.sh | sh
```

```powershell
# Windows
powershell -ExecutionPolicy Bypass -c "irm https://github.com/Kiriketsuki/kifune/releases/latest/download/kifune-installer.ps1 | iex"
```

The user needs two things. The first is the T3 Code desktop app with
Settings > Labs > Linked environments on. The second is a boat.dev account on
a paid plan or a trial.

## When something fails

1. Run `kifune doctor` first. Each FAIL and WARN line ends with
   `fix: <command>`. Quote that line to the user.
2. If `boat_up` fails, kifune rolls back on its own and names the failed
   step. Report the step and the error. Do not retry in a loop.
3. If the clone step fails on a missing branch, check that you pushed it.
4. If the delegated thread does not start, run `boat_exec` with
   `t3 thread list --json` to see the remote state.

## Costs and cleanup

- boat bills each sandbox per second while it runs. The `sandbox_type` config
  key picks `small`, `default`, `large` or `xlarge`.
- On 2026-12-01 the `default` type cost about USD 0.036 per hour. The range
  ran from about USD 0.018 per hour (`small`) to USD 0.072 per hour
  (`large`). Check the boat pricing page for current rates. One measured
  `cargo test` run cost USD 0.0006.
- The reaper runs every 60 s inside `kifune mcp`, and once on each
  `kifune reap`. It does not run when no MCP session is open.
- The reaper deletes a sandbox after `idle_minutes` (default 10) with no T3
  thread activity and no `boat_exec` call. It deletes a sandbox that never
  ran a thread or an exec `idle_minutes` after `boat_up` returns. kifune
  versions without the fix for Kiriketsuki/kifune#47 wait 3 x
  `idle_minutes`. A running `boat_exec` call holds the sandbox until its
  timeout ends. It deletes any sandbox at `ttl_minutes` (default 60).
- boat stops each sandbox at its TTL even when no reaper runs.
- Before you end a session that started sandboxes, call `boat_list`. Call
  `boat_down` on each sandbox you started that has no work left.

## Security notes

- The T3 port on the sandbox is public. A 5-minute pairing credential and T3
  session auth protect it.
- boat puts the user's Claude and Codex logins on the sandbox as tokens.
- `gh` on the sandbox stays signed out unless `gh_signin` is true. Then agents
  there can commit, push and open PRs as the user. For an owner in
  `explicit_owners`, `gh` sign-in is always off.
- Never put a secret in the task text. kifune masks keys in its own output,
  not in yours.

The full threat model: https://github.com/Kiriketsuki/kifune/blob/main/docs/threat-model.md
