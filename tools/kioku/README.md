# kioku: shared SIM CLI, hook, and migration

`kioku` reads and writes one shared memory store across several agent harnesses.
The design follows Self-Improvement Memory (SIM), arXiv 2611.18856, App. D.1 to D.3.
This directory holds code only. The data lives in a separate private repo. Set its
path with `KIOKU_DIR` (legacy `KIMEMORY_DIR` also works as a fallback). The default is
`~/dev/Personal/kioku`.

The runtime needs Python 3.11 or later and the standard library only. SQLite must
have FTS5.

## Store layout

| Path in the data repo | Role |
|:---|:---|
| `events.jsonl`, `events-0002.jsonl`, ... | Git truth. Append-only JSONL segments |
| `.gitattributes` | `events*.jsonl merge=union` |
| `kioku.db` | Gitignored SQLite index, FTS5 with bm25. Its `st_*` tables hold the fold state |
| `kioku.db-lock` | Gitignored lock file for the index writer |
| `.kioku.lock` | Gitignored lock file. Every event writer takes it |
| `config/accounts.json` | Optional. Maps `paths` and `config_dirs` to account slugs |
| `eval/failure-queries.json` | Optional. Retrieval queries that the user writes |

Rules for the event log:

- Each event is one line that ends in `\n`. A writer appends all its lines with one
  `write()` call under the lock.
- Each event must match `schemas/<op>.schema.json` before the write.
- IDs carry the machine prefix: `<host>.<letter>-<16 Crockford chars>`, for example
  `dev-laptop.P-01M8EVG0FJ4M4P3M`. Letters: E event, F fact, P problem, A attempt.
- A writer never renames a segment. At 50 MB (`KIOKU_ROTATE_BYTES`, fallback
  `SIM_ROTATE_BYTES`) it starts the next segment. Two clones that start the same new
  segment still merge with the union driver.
- The index drops duplicate `eid` values and applies events in `(ts, eid)` order. An
  event that names a record that does not exist yet waits, and shows as an anomaly,
  until the record appears. So any line order from a union merge, and clock skew
  between machines, give the same content hash.
- The index keeps the fold state as SQLite rows, one per record. An update reads only
  new bytes and writes only the rows it touched, in one transaction. One new event
  costs about the same at 50k and at 200k events.
- The index replays the log after a segment rewrite, an out-of-order event, a
  problem merge or an index version change. Version 4 rebuilds a version 3 index
  on first open. It leaves the event files intact and uses empty strings for
  missing `axis` and `assumption` fields.
- The hook reads at most 4 MB of new log (`KIOKU_HOOK_BUDGET_BYTES`, fallback
  `SIM_HOOK_BUDGET_BYTES`). For more, it shows the old index with an "index stale"
  warning and updates the index in the background.

## Event ops

| Op | Effect |
|:---|:---|
| `fact.put` | Create or replace a fact (`user`, `project`, `reference`) |
| `fact.retire` | Mark a fact as wrong or stale |
| `problem.open` | Open a problem: a root-cause hypothesis |
| `problem.cite` | Count a citation of a problem before an edit |
| `problem.close` | Close a problem |
| `problem.merge` | Alias one problem to another. Both attempt lists stay |
| `attempt.add` | Add an attempt with its prediction. It stays pending |
| `attempt.observe` | Record the outcome. The judge must differ from the author |

Every event carries `account` (a lowercase slug, default `personal`) and `repo` (git
toplevel name, or `*`). Account slugs use 1 to 32 characters matching
`^[a-z0-9][a-z0-9_-]{0,31}\Z`. Optional `$KIOKU_DIR/config/accounts.json` maps
`paths` and `config_dirs` to account names:

```json
{
  "work": {
    "paths": ["~/work"],
    "config_dirs": [".claude-work"]
  }
}
```

## Mapping from SIM App. D.3

| SIM field | kioku field |
|:---|:---|
| `id`, `name`, `opened_round`, `attempts[]` | Same names on the problem |
| `aliases` | `problem.merge` events, shown by `kioku show` |
| attempt `what`, `files`, `predicted`, `domain` | Same names on `attempt.add` |
| attempt `fixed`, `missed`, `passed`, `total` | On `attempt.observe` |
| attempt `round` | The date or session label of the attempt. There are no RSI rounds |
| attempt `sample` | Optional label of the candidate, empty by default |
| attempt `accepted` | True when the agent applied the edit |
| attempt `backfilled` | True for an attempt rebuilt from an old feedback memory |
| `next_id`, `carried_from` | Not used. IDs are machine-prefixed and need no counter |

kioku adds `author`, `judge`, and `evidence`. An attempt with no observation is
pending. The CLI and the fold apply one gate (`lib/kioku/gate.py`). They drop
format characters and default ignorable code points, NFKC-normalize, lowercase,
and compare the part before `@`. Confusable letters from other scripts pass the
gate. `kioku show` prints the judge and the author, so that gaming stays visible. The
fold refuses an observation with a blank judge or blank evidence. It also refuses a
judge who is the author. It reports each refusal as an anomaly. `kioku rebuild --check`
lists anomalies and broken lines.

## Commands

`kioku read | search | brief | show | cite | predict | observe | pending | fact | merge | rebuild`.
Place global flags (`--account`, `--repo`, `--actor`, `--all-scopes`) before the
subcommand, for example `kioku --all-scopes read` or `kioku --account work pending`.
Run `kioku <command> --help` for flags. See `skills/core/kioku/SKILL.md` for the workflow.

Other entry points:

| Script | Role |
|:---|:---|
| `bin/kioku-hook` | SessionStart hook. Plain-text index, under 10,000 characters. Fails open |
| `bin/kioku-migrate` | Migrate Claude auto-memory files. Dry run by default |
| `bin/kioku-recall` | recall@k of `kioku search` on the user's failure queries |

### Recall prior attempts

```bash
kioku brief --files src/worker.py,tests/ --query "timeout lock" --failed-only --limit 5
kioku predict write-lock --what "Serialize writes" --files src/worker.py \
  --predicted "test_timeout" --axis B --assumption "Two writers compete for the lock"
```

Use a problem ID or a slug with `predict`. A slug matches an open problem by slug
or name in the current account and repository. If none matches, Kioku opens a
problem and saves the attempt in one batch. Use `kioku cite write-lock` to cite it.

To open a problem without a slug, run `kioku predict --new "Writes time out" --what "Serialize writes"`.
Kioku prints the attempt ID to stdout and reports a new problem ID on stderr.
If a record ID fails, check `kioku read` for the problem ID.

`predict` accepts an optional Circle axis (`A` through `F` or empty) and an optional
assumption. The index stores each distinct attempt and path pair in `attempt_files`.
Separate FTS5 tables hold record text and attempt text. Both `search` and `brief`
check each attempt's scope before they rank its text, assumption and judged outcomes.
A shared problem can match its own name or notes even when its attempts span repos.

`brief` accepts any combination of the flags above. It searches the current account
and repo, including global records. File matches use exact paths or directory prefixes.
Problems that match both files and text come first. Exact paths outrank directories,
then FTS5 BM25 orders text matches. With neither filter, the latest problems with attempts come first.

Each line shows a problem ID and name, plus any axes, refuted assumptions and outcomes.

Use `--failed-only` for attempts where a judge reports a miss or fewer passes than the total.
Only these attempts contribute refuted assumptions.
The default limit is five problems. Output stops at 25 lines.
If the store is missing, unreadable or busy, `brief` writes one line to stderr and exits 0.

## Install

Clone the data repo to `~/dev/Personal/kioku`, or set `KIOKU_DIR`.
Replace `<hub>` with the absolute path to the hub checkout.

### Windows

Add `<hub>\tools\kioku\bin` and `<hub>\tools\circle` to your user PATH.
Open a new terminal. The launchers use `py -3` or `python`.
Run `kioku.cmd`, `kioku-migrate.cmd`, `kioku-recall.cmd` and `circle-bisect.cmd` from any repository.
For SessionStart, use `cmd.exe /c kioku-hook.cmd` or `python "<hub>\tools\kioku\bin\kioku-hook.py"`.

### Linux

1. Create `~/.local/bin` and include it in PATH.
   From the hub checkout, run `ln -s "$PWD/tools/circle/bisect-hunks.py" ~/.local/bin/circle-bisect`.
2. Link the entry points:
   `ln -s "$PWD"/tools/kioku/bin/{kioku,kioku-hook,kioku-migrate,kioku-recall} ~/.local/bin/`
3. Link the agy adapter:
   `ln -s "$PWD"/harnesses/antigravity/hooks/agy-hook-adapter.py ~/.local/bin/agy-hook-adapter`
4. Register the hook:
   - Claude Code: `bash "$HOME/.local/bin/kioku-hook"` under `hooks.SessionStart` in
     each `settings.json`.
   - Codex: `bash "$HOME/.codex/hooks/normalize-lifecycle-hook.sh" SessionStart "$HOME/.local/bin/kioku-hook"` in `~/.codex/hooks.json`. Then trust it with `/hooks` in the Codex TUI. Codex skips a hook with no trusted hash.
   - Antigravity: see `harnesses/antigravity/README.md`.
5. Link the `kioku` skill: `setup/components/skills-core.conf` links `skills/core/kioku` into
   `~/.claude/skills/kioku`. For Codex (`~/.agents/skills/kioku`) or Antigravity
   (`~/.gemini/config/skills/kioku`), symlink `skills/core/kioku` into the harness skills
   directory.

## Tests

```
python -m pytest tools/kioku/tests          # needs pytest, and jsonschema for the schema check
python tools/kioku/tests/stress_concurrency.py 8 500 20
python -m pytest -qs tools/kioku/tests/test_brief.py -k benchmark
```

The benchmark uses 1,000 synthetic attempts. It reports median warm query time
with digest formatting and median wall time for a new CLI process separately.
The 5 ms target applies to the warm query.

`tests/fixtures/` holds one scrubbed SessionStart payload per harness, captured
from a live session.
