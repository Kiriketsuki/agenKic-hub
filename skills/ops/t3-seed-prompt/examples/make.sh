#!/usr/bin/env bash
# Rebuilds every worked example from the templates. Run it after a template
# change, then commit the result. tests/seed.test.sh fails on a stale example.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
seed="$here/../seed.mjs"
out="${1:-$here}"

gen() { local name="$1"; shift; node "$seed" "$@" > "$out/$name.txt"; }

gen owner-long --role owner-long --title "Owner: notes-app" \
  --project "notes-app (T3 project notes-app)" --machine "workstation" --parent "Chief-of-staff bot" \
  --task "Own notes-app end to end: triage the open issues, ship the sync fix, keep main green." \
  --done "No open P1 issue, main is green, every child is settled."
gen owner-oneshot --role owner-oneshot --title "Owner: agenKic-hub · seed prompt generator #132" \
  --project "agenKic-hub" --machine "dev-laptop" --parent "Chief-of-staff bot" \
  --task "Add a skill that builds the seed prompt for a new T3 thread from its role." \
  --done "The skill and examples are merged on main and the final report is posted."
gen orch --role orch --title "Orch: notes-app · sync-rewrite #40" \
  --project "notes-app" --machine "workstation" --parent "Owner: notes-app" \
  --slug "sync-rewrite" \
  --task "Coordinate the sync rewrite: one Plan child, then Build and Test children per module." \
  --done "Every sync PR is merged and every child is settled."
gen build --role build --title "Build: sync · conflict-resolver #41" \
  --project "notes-app" --machine "workstation" --parent "Orch: notes-app · sync-rewrite #40" \
  --slug "sync-rewrite" \
  --task "Add the three-way conflict resolver on branch feature/41-sync-rewrite." \
  --done "The PR is open with green CI and the resolver tests pass."
gen fix --role fix --title "Fix: api · upload-timeout #108" \
  --project "notes-app" --machine "workstation" --parent "Owner: notes-app" \
  --slug "upload-timeout" \
  --task "Uploads over 20 MB time out after 30 s. Find and fix the cause on branch bug/108-upload-timeout." \
  --done "A 50 MB upload passes in the regression test and the PR is open with green CI."
gen test --role test --title "Test: sync · offline-edits" \
  --project "notes-app" --machine "workstation" --parent "Orch: notes-app · sync-rewrite #40" \
  --slug "sync-rewrite" \
  --task "Write end-to-end tests for edits made offline and synced later." \
  --done "The tests run in CI and the report lists pass and fail counts."
gen review --role review --title "Review: #77" \
  --project "notes-app" --machine "workstation" --parent "Owner: notes-app" \
  --task "Review PR #77, the sync conflict resolver." \
  --done "A verdict on the exact head SHA is posted to the parent."
gen diagnose --role diagnose --title "Diagnose: sync · duplicate-notes" \
  --project "notes-app" --machine "workstation" --parent "Orch: notes-app · sync-rewrite #40" \
  --slug "sync-rewrite" \
  --task "Some users see each note twice after a sync. Find the root cause." \
  --done "A diagnosis report with cited evidence reaches the parent."
gen plan --role plan --title "Plan: sync-rewrite" \
  --project "notes-app" --machine "workstation" --parent "Orch: notes-app · sync-rewrite #40" \
  --slug "sync-rewrite" \
  --task "Plan the move from last-write-wins to a three-way merge." \
  --done "The parent approves the plan."
gen audit --role audit --title "Review: sync audit" \
  --project "notes-app" --machine "workstation" --parent "Owner: notes-app" \
  --compare "Review: #77" \
  --task "Audit the merged sync code for data loss paths." \
  --done "Your audit and the compared notes reach the parent."
gen testbed --role testbed --title "Scratch: CRDT spike" \
  --project "notes-app" --machine "workstation" --parent "Owner: notes-app" \
  --task "Try a CRDT library on the note model and measure sync size." \
  --done "A short report with numbers and a recommendation reaches the parent."
gen team-orch --role orch --addon "$here/../assets/team-add-on.example.md" --title "Orch: Dashboards · fleet-layout #120" \
  --project "<dashboards repo>" --machine "dev-laptop" --parent "Owner: Interface" \
  --slug "fleet-layout" \
  --task "Coordinate the fleet dashboard push across the Build and Test children." \
  --done "Every dashboard PR is merged and every child is settled."
