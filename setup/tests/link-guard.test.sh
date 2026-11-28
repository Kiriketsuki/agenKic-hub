#!/usr/bin/env bash
# Checks that setup.sh does not write an install component through a link.
# Run: bash setup/tests/link-guard.test.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
setup="$here/../setup.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
printf 'components: harness-codex\n' > "$work/answers.yml"
fail=0
check() {
    if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi
}

# Case 1: ~/.codex/hooks is a link into another tree.
mkdir -p "$work/a/.codex" "$work/vault/hooks"
echo keep > "$work/vault/hooks/codex-hook-adapter.py"
ln -s "$work/vault/hooks" "$work/a/.codex/hooks"
out="$(HOME="$work/a" bash "$setup" --profile "$work/answers.yml" 2>&1)"
check "linked hooks dir is skipped" '[[ "$out" == *"target resolves elsewhere, skipped. Use --force"* ]]'
check "vault file is unchanged" '[ "$(cat "$work/vault/hooks/codex-hook-adapter.py")" = keep ]'
check "no backup lands in the vault" '[ "$(ls "$work/vault/hooks" | wc -l)" -eq 1 ]'

# Case 2: ~/.codex itself is a link.
mkdir -p "$work/b" "$work/elsewhere"
ln -s "$work/elsewhere" "$work/b/.codex"
out="$(HOME="$work/b" bash "$setup" --profile "$work/answers.yml" 2>&1)"
check "linked target dir is skipped" '[[ "$out" == *"target resolves elsewhere"* ]]'
check "nothing written through it" '[ -z "$(ls -A "$work/elsewhere")" ]'

# Case 3: plain directories install, and tests/ stays out.
mkdir -p "$work/c/.codex"
HOME="$work/c" bash "$setup" --profile "$work/answers.yml" >/dev/null 2>&1
check "hook files are installed" '[ -f "$work/c/.codex/hooks/codex-hook-adapter.py" ]'
check "tests are not installed" '[ ! -e "$work/c/.codex/hooks/tests" ]'

# Case 4: --force writes through the link.
out="$(HOME="$work/a" bash "$setup" --profile "$work/answers.yml" --force 2>&1)"
check "--force writes through the link" '[ "$(cat "$work/vault/hooks/codex-hook-adapter.py")" != keep ]'

exit "$fail"
