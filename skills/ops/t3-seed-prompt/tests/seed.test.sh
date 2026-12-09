#!/usr/bin/env bash
# Checks seed.mjs: the examples are current, no prompt without --autoconnect
# names the AutoConnect group, and bad input fails.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
seed="$here/seed.mjs"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
bad() { echo "FAIL: $*"; fails=$((fails + 1)); }

bash "$here/examples/make.sh" "$tmp"
for f in "$tmp"/*.txt; do
  name="$(basename "$f")"
  cmp -s "$f" "$here/examples/$name" || bad "examples/$name is stale. Run examples/make.sh"
  case "$name" in
    autoconnect-*) grep -q 'AUTOCONNECT ADD-ON' "$f" || bad "$name lacks the add-on" ;;
    *) if grep -qiE 'autoconnect|aurrigo|kifune|boat|rigo' "$f"; then bad "$name leaks AutoConnect text"; fi ;;
  esac
  grep -q 'CIRCLE RULE' "$f" || bad "$name lacks the Circle rule"
  grep -q 'NEEDS YOU: nothing' "$f" || bad "$name lacks the NEEDS YOU rule"
done

base=(--project p --machine m --parent "Owner: p" --task t --done d)
node "$seed" --role build --title "Fix: x" "${base[@]}" >/dev/null 2>&1 && bad "wrong prefix passed"
node "$seed" --role build --title "Build: x" --project p >/dev/null 2>&1 && bad "missing slot passed"
node "$seed" --role audit --title "Review: x" "${base[@]}" >/dev/null 2>&1 && bad "audit without --compare passed"
node "$seed" --role nope --title "Build: x" "${base[@]}" >/dev/null 2>&1 && bad "unknown role passed"
[ "$(node "$seed" --list | wc -l)" -eq 11 ] || bad "--list does not show 11 roles"

if [ "$fails" -ne 0 ]; then echo "$fails failure(s)"; exit 1; fi
echo "seed tests: pass"
