# Shared memory with kioku (SIM)

`kioku` stores problem hypotheses, fix attempts, and durable facts in one append-only event log. Claude Code, Codex CLI, Antigravity (`agy`), Grok Build, and T3 Code read and write the same store across sessions and machines.

The code lives in `tools/kioku/` in this public hub. Your data lives in a separate private git repository pointed to by `KIOKU_DIR` (legacy `KIMEMORY_DIR` and `SIM_*` environment variables work as fallbacks).

## Prerequisites

- Python 3.11 or newer (standard library only, no third-party packages required).
- SQLite compiled with FTS5 support.
- Git on `PATH` across shells and headless services.

## Create the private memory repository

Keep memory events, personal facts, and internal repository scopes out of `agenKic-hub`. Initialize a dedicated private repository, for example at `~/dev/Personal/kioku`:

```bash
mkdir -p ~/dev/Personal/kioku
cd ~/dev/Personal/kioku
git init
```

Create `.gitattributes` so concurrent appends on multiple machines merge without manual conflict edits:

```gitattributes
events*.jsonl merge=union
```

Writers append one JSON object per line under an exclusive lock (`fcntl.flock`) and rotate to `events-0002.jsonl` at 50 MB (`KIOKU_ROTATE_BYTES`, fallback `SIM_ROTATE_BYTES`). During indexing, `kioku` drops duplicate `eid` values and sorts events by `(ts, eid)`, so union-merged segments produce the same SQLite state on every clone.

Create `.gitignore` so local SQLite indexes and lock files stay untracked:

```gitignore
kioku.db
kioku.db-*
.kioku.lock
```

Commit both files and push to your private remote repository:

```bash
git add .gitattributes .gitignore
git commit -m "chore: initialize kioku store"
git remote add origin <your-private-repo-url>
git push -u origin main
```

Optional: create `$KIOKU_DIR/config/accounts.json` in your private repository to map workspaces without publishing local paths. Each account key maps `paths` (workspace root prefixes) and `config_dirs` (harness config directory names or paths):

```json
{
  "work": {
    "paths": ["~/work"],
    "config_dirs": [".claude-work"]
  }
}
```

Account slugs use 1 to 32 characters matching `^[a-z0-9][a-z0-9_-]{0,31}\Z`. By default, `kioku` tags events under `personal` unless `KIOKU_ACCOUNT` or `--account` overrides it.

## Set KIOKU_DIR and install binaries

Symlink the CLI, session hook, migration helper, and recall evaluator into `~/.local/bin/`:

```bash
mkdir -p ~/.local/bin
ln -s /path/to/agenKic-hub/tools/kioku/bin/{kioku,kioku-hook,kioku-migrate,kioku-recall} ~/.local/bin/
ln -s /path/to/agenKic-hub/harnesses/antigravity/hooks/agy-hook-adapter.py ~/.local/bin/agy-hook-adapter
```

Add `~/.local/bin` to `PATH` in `~/.profile` (or `~/.zshrc`) and in `~/.t3/service.env` when running T3 Code.

If your private repository sits outside the default `~/dev/Personal/kioku` path, set `KIOKU_DIR` in your shell profile and in `~/.t3/service.env`:

```bash
export KIOKU_DIR="$HOME/dev/kioku"
```

Verify the setup from any directory:

```bash
kioku rebuild --check
kioku read
```

## Wire SessionStart hooks

At session start, `kioku-hook` reads open problems in scope and prints a `[kioku index]` summary under 10,000 characters. It always exits `0` so a store error never blocks a session. When more than 4 MB of unread events exist (`KIOKU_HOOK_BUDGET_BYTES`, fallback `SIM_HOOK_BUDGET_BYTES`), it prints the existing index with a stale warning and updates `kioku.db` in the background. It also triggers a throttled background `git fetch` and warns when `events*.jsonl` has uncommitted lines or lags behind `origin`.

### Claude Code

Add `kioku-hook` under `hooks.SessionStart` in `~/.claude/settings.json` (and any secondary config directory that does not symlink `settings.json`):

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"$HOME/.local/bin/kioku-hook\"",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

### Codex CLI

Install the Codex hook wrappers from `harnesses/codex/hooks/` into `~/.codex/hooks/` using `./setup/setup.sh` (select `harness-codex`) or by copying the directory. Then register `kioku-hook` in `~/.codex/hooks.json`:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "",
        "hooks": [
          {
            "type": "command",
            "command": "bash \"$HOME/.codex/hooks/normalize-lifecycle-hook.sh\" SessionStart \"$HOME/.local/bin/kioku-hook\"",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

Open Codex CLI and run `/hooks` in the TUI to trust the new hook entry. Codex skips hooks without a trusted hash. See [the Codex hooks README](https://github.com/Kiriketsuki/agenKic-hub/blob/main/harnesses/codex/hooks/README.md) for wrapper behavior.

### Antigravity (`agy`)

Copy or merge [`harnesses/antigravity/hooks.example.json`](https://github.com/Kiriketsuki/agenKic-hub/blob/main/harnesses/antigravity/hooks.example.json) into `~/.gemini/config/hooks.json`:

```json
{
  "kioku-index": {
    "SessionStart": [
      {
        "type": "command",
        "command": "python3 ~/.local/bin/agy-hook-adapter SessionStart ~/.local/bin/kioku-hook",
        "timeout": 20
      }
    ]
  }
}
```

[`agy-hook-adapter.py`](https://github.com/Kiriketsuki/agenKic-hub/blob/main/harnesses/antigravity/hooks/agy-hook-adapter.py) runs `kioku-hook` with a 15-second child timeout (`AGY_HOOK_TIMEOUT`) inside the 20-second hook limit and wraps plain stdout as `injectSteps`. If you run standalone `agy` alongside T3 Code, point both config directories at the same `hooks.json` as noted in [Setting up T3 Code](../tips/t3-code-setup.md).

### Grok Build and T3 Code

Grok Build can invoke `kioku` from the terminal or read compatible Claude Code hooks. See [Connecting Grok Build](../tips/connecting-grok.md) to avoid duplicate hook firing across `~/.claude/settings.json` and `~/.grok/hooks/`. Under T3 Code, set `KIOKU_DIR` and `PATH` in `~/.t3/service.env` so background threads resolve both `kioku` and `kioku-hook`.

## Daily usage

`setup/components/skills-core.conf` links `skills/core/kioku` into `~/.claude/skills/kioku` when you install `skills-core`. For Codex CLI (`~/.agents/skills/kioku`), Antigravity (`~/.gemini/config/skills/kioku`), or other harnesses, symlink `skills/core/kioku` into the harness skills directory. See [Manual symlinks](../setup/symlinks.md), [the kioku skill](https://github.com/Kiriketsuki/agenKic-hub/blob/main/skills/core/kioku/SKILL.md), and [tools/kioku/README.md](https://github.com/Kiriketsuki/agenKic-hub/blob/main/tools/kioku/README.md) for full details.

| Command | Purpose |
| :--- | :--- |
| `kioku read [--full]` | Print open problems in scope (same output as the session hook). |
| `kioku search "<query>"` | Run BM25 search over stored facts and problems (`--kind fact\|problem`). |
| `kioku brief [--files a,b] [--query "timeout lock"] [--failed-only] [--limit 5]` | Find prior attempts by file or text in the current scope. |
| `kioku show <id>` | Inspect full JSON details for a problem, fact, or attempt. |
| `kioku cite <id>` / `kioku cite --new "<cause>"` | Cite an existing problem before editing, or open a new problem record. |
| `kioku predict <id> --what "..." --files a,b --predicted "..." [--axis B] [--assumption "..."]` | Log the change and expected checks. Both Circle fields are optional. |
| `kioku observe <attempt-id> --judge <id> --evidence "..."` | Record verification results from a separate judge (author cannot self-judge). |
| `kioku pending` | List attempts waiting for an observed outcome, oldest first. |
| `kioku fact add \| list \| retire` | Record, list, or retire `user`, `project`, and `reference` facts. |
| `kioku merge FROM INTO` / `kioku merge --identical` | Merge duplicate open problems while preserving both attempt histories. |
| `kioku rebuild [--check]` | Fold `events*.jsonl` into `kioku.db` and report broken lines or anomalies. |

Helper scripts shipped alongside `kioku`:

- `kioku-migrate`: dry-run migration from legacy auto-memory markdown files into a temporary store. Pass `--apply` after inspecting the dry-run report.
- `kioku-recall`: measures retrieval `recall@k` against optional `eval/failure-queries.json` queries.

Scope defaults to the current account and git repository basename (`*` outside a repository). Pass global flags (`--account`, `--repo`, `--actor`, `--all-scopes`) before the subcommand, for example `kioku --all-scopes read` or `kioku --account work pending`. After write sessions, commit and push `events*.jsonl` inside `KIOKU_DIR` so other machines pull the new events.

### Check a previous fix

If a worker times out, check what other agents tried before you change it.

```bash
kioku brief --files src/worker.py,tests/ --query "timeout lock"
```

The first results match both the file list and the search terms. Exact paths take
priority over directory prefixes. Kioku uses BM25 to rank text matches, including
assumptions and checks that a judge marked as missed or fixed.

Each line gives the problem ID and shows which axes agents tried. Use
`kioku show <id>` for the full history. Add `--failed-only` to see attempts where a
judge recorded a miss or fewer passes than the total. The digest lists the
assumptions from these attempts under `refuted`.

`brief` shows five problems by default and caps output at 25 lines. If the store is
missing, unreadable or busy, the command prints a diagnostic to stderr and exits 0.

To test a different approach, set `problem` to the ID from the digest. Choose an axis from `A` through `F` and state what the change assumes.

```bash
kioku predict "$problem" --what "Serialize writes" --files src/worker.py \
  --axis B --assumption "Two writers compete for the lock" --predicted test_timeout
```

Have a different judge run the check and record the result with `kioku observe`.
Kioku rebuilds older indexes automatically. Existing attempts need no edits.

## Public vs private boundary

| Artifact | Location | Visibility | Notes |
| :--- | :--- | :--- | :--- |
| `kioku` CLI, schemas, hook scripts, skill prompt | `agenKic-hub` (`tools/kioku/`, `skills/core/kioku/`, `harnesses/`) | Public | Contains code and schema contracts only. |
| `events*.jsonl`, `.gitattributes`, `config/accounts.json` | Private `KIOKU_DIR` repo | Private | Holds problem names, fix attempts, workspace paths, and facts. |
| `kioku.db`, lock files | Local machine inside `KIOKU_DIR` | Gitignored | Local FTS5 index rebuilt deterministically from `events*.jsonl`. |

Never copy private memory records, local paths, or employer repository details back into `agenKic-hub`. For how `kioku` fits into a multi-harness workstation and control-plane setup, see [Replicating This Setup](../tips/replicate-setup.md).
