# Find the smallest changes a check needs

Run this tool from a Git repository with Python 3.11 or later and a POSIX shell.

```sh
python3 tools/circle/bisect-hunks.py --base main --candidate HEAD \
  --cmd 'python3 -m pytest -q tests/test_fix.py' --runs 2 --out fix.patch
```

Use a trusted command that exits zero on success. The tool runs it at the root of a temporary detached worktree.
Every base run must fail. The first passing base run stops the search.
The candidate and each accepted patch must pass every run. Each run starts from a clean checkout.
Use `--runs` to set the count (default 1). A timeout aborts the search. The default limit is 120 seconds per command.

The tool first probes halves for a single passing hunk. If that fails, Zeller’s ddmin tests groups and their complements.
It caches each result and treats patches that fail `git apply --check` as failures.
Binary and mode-only changes each count as one hunk per file.

The JSON report lists `total_hunks`, `kept_hunks`, and `dropped_hunks`.
The `cmd_runs` count excludes preflight and counts each command invocation during the search.
For a deterministic check, `verified_minimal` means removing any single remaining hunk breaks the check or patch.
Other passing patches may be smaller.

Apply the patch to the base with `git apply fix.patch`. The tool overwrites the path you specify with `--out`.
Omit that option to create a private temporary file. The report gives its location in `patch_path`.
