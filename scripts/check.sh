#!/usr/bin/env bash
# Fast local verification runner mirroring CI checks.
# Pass --full to also run git history internal-text scans and the kioku stress test.
set -euo pipefail

FULL=0
for arg in "$@"; do
  case "$arg" in
    --full) FULL=1 ;;
    -h|--help)
      echo "usage: scripts/check.sh [--full]"
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

for cmd in bash python3 node shellcheck; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "scripts/check.sh: missing required command: $cmd" >&2
    exit 2
  }
done

START_TS="$(date +%s)"

echo "==> Running pytest suites (harnesses, tools, circle, kioku, skills)"
python3 -m pytest -q \
  harnesses/claude-code/hooks/tests \
  harnesses/codex/hooks/tests \
  harnesses/antigravity/hooks/tests \
  harnesses/shared/hooks/tests \
  tools/tests \
  tools/circle/tests \
  tools/kioku/tests \
  skills/core/critique-loop/scripts/test_evaluate.py \
  skills/writing/cover-letter/tests \
  skills/writing/kiconmaker/scripts/tests \
  tools/stream-launcher/tests

echo "==> Running kilint pytest suite"
(cd skills/writing/kilint && python3 -m pytest -q)

echo "==> Running kisometric Node tests"
node --test skills/writing/kisometric/tests/kisometric.test.mjs

echo "==> Running setup shell tests"
for f in setup/tests/*.test.sh; do
  echo "--- $f"
  bash "$f"
done

echo "==> Running t3-seed-prompt tests"
bash skills/ops/t3-seed-prompt/tests/seed.test.sh

echo "==> Running workflow smoke tests and syntax checks"
shopt -s nullglob
smoke_files=(workflows/*.smoke.mjs)
if [ "${#smoke_files[@]}" -eq 0 ]; then
  echo "scripts/check.sh: no workflows/*.smoke.mjs found" >&2
  exit 1
fi
for f in "${smoke_files[@]}"; do
  node "$f" >/dev/null
done
tmp_wf="$(mktemp -d)"
trap 'rm -rf "$tmp_wf"' EXIT
for f in workflows/*.mjs; do
  case "$f" in
    *.smoke.mjs)
      node --check "$f"
      ;;
    *)
      {
        echo 'async function __workflow() {'
        sed 's/^export const meta/const meta/' "$f"
        echo
        echo '}'
      } > "$tmp_wf/check.mjs"
      node --check "$tmp_wf/check.mjs"
      ;;
  esac
done

echo "==> Running shellcheck"
shellcheck -S warning \
  scripts/check.sh \
  setup/setup.sh \
  setup/walkthrough.sh \
  setup/relink.sh \
  config/tmux/scripts/palette.sh \
  tools/check-internal-text.sh \
  harnesses/claude-code/hooks/*.sh \
  skills/ops/t3-seed-prompt/tests/seed.test.sh \
  setup/tests/setup-regression.test.sh

echo "==> Checking SKILL.md frontmatter and dollar-digit rules"
python3 - <<'PY'
import glob
import re
import sys

try:
    import yaml
except ImportError:
    print("scripts/check.sh: PyYAML is required for SKILL.md frontmatter checks", file=sys.stderr)
    sys.exit(2)

DESC_LIMIT = 1536
PATTERN = re.compile(r"\$[0-9]")
FENCE = re.compile(r"^\s*(```|~~~)")
errors = 0
paths = sorted(glob.glob("skills/*/*/SKILL.md"))
if not paths:
    print("No skills/*/*/SKILL.md files found", file=sys.stderr)
    sys.exit(1)

for path in paths:
    text = open(path, encoding="utf-8").read()
    lines = text.split("\n")
    if lines[0].strip() != "---" or "---" not in [line.strip() for line in lines[1:]]:
        print(f"{path}: Missing YAML frontmatter", file=sys.stderr)
        errors += 1
        continue
    end = [line.strip() for line in lines[1:]].index("---") + 1
    meta = yaml.safe_load("\n".join(lines[1:end])) or {}
    if not isinstance(meta, dict) or not str(meta.get("name") or "").strip() or not str(meta.get("description") or "").strip():
        print(f"{path}: Invalid frontmatter name/description", file=sys.stderr)
        errors += 1
    size = len(str(meta.get("description") or "")) + len(str(meta.get("when_to_use") or ""))
    if size > DESC_LIMIT:
        print(f"{path}: description + when_to_use is {size} chars (max {DESC_LIMIT})", file=sys.stderr)
        errors += 1
    fence = None
    for number, line in enumerate(lines, 1):
        match = FENCE.match(line)
        if match:
            marker = match.group(1)
            fence = marker if fence is None else (None if fence == marker else fence)
            continue
        if fence is None and PATTERN.search(line):
            print(f"{path}:{number}: '$' before a digit acts as a skill argument placeholder; write USD instead", file=sys.stderr)
            errors += 1

print(f"Checked {len(paths)} skills, {errors} error(s)")
sys.exit(1 if errors else 0)
PY

if [ "$FULL" -eq 1 ]; then
  echo "==> Running full internal-text scan (--history)"
  bash tools/check-internal-text.sh --history
  echo "==> Running kioku concurrency stress test"
  python3 tools/kioku/tests/stress_concurrency.py 8 500 20
else
  echo "==> Running internal-text tree scan"
  bash tools/check-internal-text.sh
fi

ELAPSED=$(( $(date +%s) - START_TS ))
echo "scripts/check.sh: all checks passed in ${ELAPSED}s"
