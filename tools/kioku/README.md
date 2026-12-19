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
  `dev-laptop.P-01M8EVG0FJ4M4P3M`. Letters: E event, F fact, P problem, A attempt,
  S Sirke loop, R Sirke record.
- Sirke records and fact links live in the same `events*.jsonl` segments as facts,
  problems, and attempts. That single stream reuses `.gitattributes` union merge,
  `.kioku.lock`, atomic cross-entity batches, segment rotation, incremental
  `st_segments` tracking, and `kioku rebuild --check`.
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
  problem merge or an index version change. Version 5 rebuilds older version 3 and
  version 4 indexes on first open. It leaves the event files intact and adds the
  `fact_links`, `sirke_loops`, and `sirke_records` tables.
- The hook reads at most 4 MB of new log (`KIOKU_HOOK_BUDGET_BYTES`, fallback
  `SIM_HOOK_BUDGET_BYTES`). For more, it shows the old index with an "index stale"
  warning and updates the index in the background.

## Event ops

| Op | Effect |
|:---|:---|
| `fact.put` | Create or replace a fact (`user`, `project`, `reference`) |
| `fact.retire` | Mark a fact as wrong or stale |
| `fact.link` | Create or update a typed edge between two facts or problems |
| `fact.unlink` | Remove a typed edge between two facts or problems |
| `problem.open` | Open a problem: a root-cause hypothesis |
| `problem.cite` | Count a citation of a problem before an edit |
| `problem.close` | Close a problem |
| `problem.merge` | Alias one problem to another. Both attempt lists stay |
| `attempt.add` | Add an attempt with its prediction. It stays pending |
| `attempt.observe` | Record the outcome. The judge must differ from the author |
| `sirke.open` | Open a Sirke search loop and create its root `circle` record |
| `sirke.verdict` | Record a `go` or `no-go` reviewer verdict with evidence |
| `sirke.spoke` | Record a spoke, idea, turn, or postmortem with orthogonal axis |
| `sirke.compare` | Record a comparison of candidate spokes with scores and evidence |
| `sirke.decide` | Record a branch or loop decision (`winner`, `pruned`, `merged-in`, `parked`, `closed`, `go`) |
| `sirke.escalate` | Record a loop escalation with evidence and optional best draft |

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

`kioku read | search | brief | show | cite | predict | observe | pending | fact | graph | sirke | merge | rebuild`.
Place global flags (`--account`, `--repo`, `--actor`, `--all-scopes`) before the
subcommand, for example `kioku --all-scopes read` or `kioku --account work pending`.
Run `kioku <command> --help` for flags. See `skills/core/kioku/SKILL.md` for the workflow.

### Fact graph links

Link facts and problems with typed directed edges (`relates_to`, `supersedes`,
`contradicts`, `belongs_to`):

```bash
kioku fact link "$from_id" "$to_id" --type relates_to --note "same failure mode" --weight 0.8 --json
kioku fact unlink "$from_id" "$to_id" --type relates_to --reason "merged" --json
kioku graph --json
```

`kioku graph --json` exports the scoped memory and Sirke graph for external tools
such as Deva Code:

```json
{
  "schemaVersion": 1,
  "scope": { "account": "personal", "repo": "demo", "allScopes": false },
  "facts": [],
  "problems": [],
  "attempts": [],
  "factLinks": [],
  "sirkeLoops": [],
  "sirkeRecords": []
}
```

Scope filtering applies `account = ? AND repo IN (?, '*')` to every table, or drops
the filter when `--all-scopes` is set. Canonical `problems` exclude merged alias
stubs and list them in `aliases`. `sirkeRecords` include all records that belong to
the returned `sirkeLoops`, with both `axis` (`A` to `F` or `""`) and `axis_label`
(`premise`, `approach`, `scope`, `tool`, `order`, `source_of_truth`).

### Sirke (formalized Circle Rule)

Sirke records Circle Rule loops in `events*.jsonl` and projects them into
`sirke_loops` and `sirke_records` in `kioku.db`. Every `kioku sirke` subcommand
supports `--json`:

```bash
kioku sirke open --title "Fix lock contention" --summary "Start Spoke 0" --slug lock-fix --json
kioku sirke verdict "$sid" --status no-go --depth 0 --summary "F1 open" --evidence "ci-log" --findings F1 --json
kioku sirke spoke "$sid" --parent "$vid" --depth 1 --axis B --summary "Split lock" --assumption "shared fd" --json
kioku sirke compare "$sid" --parent "$vid" --depth 1 --summary "B wins" --evidence "pytest" --scores '{"B":{"failing":0}}' --json
kioku sirke decide "$sid" --parent "$cid" --depth 1 --status winner --winner "$sp_id" --summary "Ship B" --evidence "pr#1" --json
kioku sirke escalate "$sid" --depth 2 --summary "Budget exhausted" --evidence "postmortems" --json
kioku sirke show "$sid" --json
kioku sirke list --json
kioku sirke import-circle /path/to/circle/records --json
```

`gate.py` enforces Sirke invariants on both CLI writes and log folds:

- `sirke.verdict`, `sirke.compare`, `sirke.decide`, and `sirke.escalate` require at
  least one non-blank evidence entry.
- `sirke.compare` requires a non-empty `scores` object.
- `sirke.spoke` requires a non-empty axis (`A` to `F`) at `depth >= 1` for `spoke` and
  `idea` records, and rejects duplicate axes among siblings sharing the same parent,
  depth, and `kind`.
- `sirke.verdict` with a linked `attempt_id` enforces `judge != author` against the
  linked SIM attempt.
- `depth` must stay within `0..max_depth` (default `max_depth = 3`).
- `kioku sirke import-circle <records-dir>` converts legacy Circle JSONL files using
  deterministic `import.S-*`, `import.R-*`, and `import.E-*` IDs so repeated runs
  and cross-clone merges stay idempotent.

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
