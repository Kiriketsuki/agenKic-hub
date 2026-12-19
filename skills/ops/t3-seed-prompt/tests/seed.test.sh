#!/usr/bin/env bash
# Checks seed.mjs: the examples are current, no prompt without --addon
# includes team add-on text, and bad input fails.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
seed="$here/seed.mjs"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fails=0
bad() { echo "FAIL: $*"; fails=$((fails + 1)); }

# seed.mjs embeds only the first text fence.
lines="$(awk '
  /^```text$/ && !start { start = NR; next }
  /^```$/ && start { print NR - start - 1; exit }
' "$here/../circle-rule/SKILL.md")"
[[ -n "$lines" ]] || bad "missing Circle text fence"
(( lines <= 32 )) || bad "Circle rule has $lines lines (maximum 32)"

# The chief-of-staff bot relies on these prefixes.
naming="$here/../t3-thread-naming/SKILL.md"
check_status() {
  grep -q '^CHANGED: ' "$1" || bad "$2 lacks the change summary"
  grep -Eq '^WAITING ON: chase .+ · watch .+ · full list .+' "$1" || bad "$2 lacks the waiting lists and tracker link"
  grep -q '^NEEDS YOU: <new decisions only' "$1" || bad "$2 lacks the new decision rule"
}
check_status "$naming" "t3-thread-naming"
check_small_roles() {
  grep -Fq '(Owner, Orch, Build or Fix) makes a Small change' "$1" || bad "$2 lacks the Small write and merge roles"
  grep -Fq '(Review, Diagnose, Plan, Audit, Test or Scratch) reports the Small change to its parent and does not make it' "$1" || bad "$2 lacks the report-only roles"
  if grep -Eq 'The lane that (finds a Small change|found it) makes' "$1"; then
    bad "$2 tells every lane to make a Small change"
  fi
}
check_small_roles "$naming" "t3-thread-naming"
grep -q '^| Small |.*No other PR stacks on it' "$naming" || bad "Small lacks the stack check"
grep -q 'Small merge.*--match-head-commit' "$naming" || bad "Small lacks the head pin"
grep -q '^| High |.*in the current exchange' "$naming" || bad "High lacks current user approval"
grep -q 'pin bump.*High-level component.*is High' "$naming" || bad "High pin bumps can bypass approval"

bash "$here/examples/make.sh" "$tmp"
for f in "$tmp"/*.txt; do
  name="$(basename "$f")"
  cmp -s "$f" "$here/examples/$name" || bad "examples/$name is stale. Run examples/make.sh"
  case "$name" in
    team-*) grep -q 'TEAM ADD-ON' "$f" || bad "$name lacks the add-on" ;;
    *) if grep -q 'TEAM ADD-ON' "$f"; then bad "$name leaks TEAM ADD-ON text"; fi ;;
  esac
  if grep -qiE '[a]utoconnect|[a]urrigo|[k]iraext|[k]iwork|[j]oachim|kifune|rigo|jovian|bossi' "$f"; then
    bad "$name leaks private or employer text"
  fi
  grep -q 'CIRCLE RULE' "$f" || bad "$name lacks the Circle rule"
  grep -Fq 'The parent settles the dead child' "$f" || bad "$name lacks the parent settlement rule"
  grep -Fq 'Read reference/search-tree.md in the circle-rule skill.' "$f" || bad "$name lacks the Circle playbook"
  check_status "$f" "$name"
  check_small_roles "$f" "$name"
  if [[ "$name" == owner-oneshot.txt ]]; then
    grep -Fq 'Do the work yourself, or start children when the job splits into sizeable parts.' "$f" || bad "$name lacks the option to work alone"
  fi
  grep -q 'NEEDS YOU: nothing' "$f" || bad "$name lacks the NEEDS YOU rule"
  grep -q 'Small merges and reports after, Normal needs green CI and a review, High needs' "$f" || bad "$name lacks the merge levels"
  grep -q 'no separate build thread' "$f" || bad "$name lacks the Small build exception"
  if grep -Fq 'Merge only if your parent tells you to.' "$f"; then
    bad "$name requires a merge go even for a Small change"
  fi
  grep -q 'read the rulings file your owner names' "$f" || bad "$name lacks the rulings check"
  grep -q 'settles itself in the turn it hands back' "$f" || bad "$name lacks child self-settlement"
  grep -q "open PR.*parent's tracker" "$f" || bad "$name lacks the open PR handoff"
  if grep -Eiq 'parent settles (you|this thread|a finished child)|settl(e|ing) (every child|(your )?children)' "$f"; then
    bad "$name still tells the parent to settle a finished child"
  fi
done

base=(--project p --machine m --parent "Owner: p" --task t --done d)
node "$seed" --role build --title "Fix: x" "${base[@]}" >/dev/null 2>&1 && bad "wrong prefix passed"
node "$seed" --role build --title "Build: x" --project p >/dev/null 2>&1 && bad "missing slot passed"
node "$seed" --role audit --title "Review: x" "${base[@]}" >/dev/null 2>&1 && bad "audit without --compare passed"
node "$seed" --role nope --title "Build: x" "${base[@]}" >/dev/null 2>&1 && bad "unknown role passed"
node "$seed" --role orch --title "Orch: notes-app" "${base[@]}" >/dev/null 2>&1 && bad "orch missing slug passed"
node "$seed" --role orch --title "Orch: notes-app sync" "${base[@]}" >/dev/null 2>&1 && bad "orch missing middle-dot slug passed"
node "$seed" --role orch --title "Orch: notes-app · sync" "${base[@]}" >/dev/null 2>&1 && bad "orch 1-word slug passed"
node "$seed" --role orch --title "Orch: notes-app · one-two-three-four" "${base[@]}" >/dev/null 2>&1 && bad "orch 4-word slug passed"
node "$seed" --role orch --title "Orch: notes-app · Bad_Slug" "${base[@]}" >/dev/null 2>&1 && bad "orch bad-case slug passed"
node "$seed" --role build --title "Build: sync" "${base[@]}" --slug "bad_slug" >/dev/null 2>&1 && bad "invalid --slug passed"
node "$seed" --role orch --title "Orch: notes-app · sync-rewrite #40" "${base[@]}" --slug "other-slug" >/dev/null 2>&1 && bad "mismatched orch --slug passed"
node "$seed" --role orch --title "Orch: notes-app · sync-rewrite #40" "${base[@]}" --slug "sync-rewrite" | grep -q "Canonical slug: sync-rewrite." || bad "valid orch --slug did not propagate"
node "$seed" --role orch --title "Orch: notes-app · sync-rewrite #40" "${base[@]}" --addon "$tmp/missing-addon.md" >/dev/null 2>&1 && bad "missing --addon path passed"
printf '# Empty\nNo fence here.\n' > "$tmp/bad-addon.md"
node "$seed" --role orch --title "Orch: notes-app · sync-rewrite #40" "${base[@]}" --addon "$tmp/bad-addon.md" >/dev/null 2>&1 && bad "invalid --addon without text block passed"
[ "$(node "$seed" --list | wc -l)" -eq 11 ] || bad "--list does not show 11 roles"

if [ "$fails" -ne 0 ]; then echo "$fails failure(s)"; exit 1; fi
echo "seed tests: pass"
